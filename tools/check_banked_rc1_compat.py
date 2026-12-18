#!/usr/bin/env python3
"""Compare public BIOS calls with BDOS disk access on disposable sparse CCS maps."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import check_banked_compat as suite
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_controlled_bios import Controlled
from check_banked_stage7_install import check_startup

PROMPT = b'\r\nB31> \rB31> _ \rB31> '


def hooks():
    """Intercept the same seven public jumps as BIOSTEST. Preserve flags and A."""
    install, restore, shims = [], [], []
    for bit, slot in enumerate((9, 10, 11, 12, 13, 14, 16)):
        addr = f'BIOS+{3*slot+1}'
        install.extend([f'LD HL,({addr})', f'LD (NEXT{bit}+1),HL',
                        f'LD HL,HOOK{bit}', f'LD ({addr}),HL'])
        restore.extend([f'LD HL,(NEXT{bit}+1)', f'LD ({addr}),HL'])
        shims.extend([f'HOOK{bit}: PUSH AF', 'LD A,(MASK)', f'OR {1<<bit}',
                      'LD (MASK),A', 'POP AF', f'NEXT{bit}: JP 0'])
    lines = ['INSTALL:', *install, 'LD A,1', 'LD (ACTIVE),A', 'RET',
             'RESTORE:', *restore, 'RET', *shims, 'END']
    return ''.join((line if ':' in line else '        '+line)+'\n' for line in lines)


def observer(folder, simulator):
    """Build a disposable controller observer from the pinned runtime sources."""
    root = simulator.parent.parent
    for name in ('z80core', 'iodevices', 'cpmsim/srcsim'):
        shutil.copytree(root/name, folder/name, ignore=shutil.ignore_patterns('*.o', '*.d'))
    src = folder/'cpmsim/srcsim'
    io = src/'simio.c'
    code = io.read_text()
    console = 'static void cond_out(BYTE data)\n{'
    command = 'static void fdco_out(BYTE data)\n{'
    check(code.count(console) == code.count(command) == 1, 'unexpected simulator source')
    code = code.replace(console, 'static int phase;\n'+console+'''
    if (data >= 0xf1 && data <= 0xf3) phase = data;
''').replace(command, command+'''
    if (phase == 0xf1 || phase == 0xf2) {
        FILE *log = fopen("selection.log", "a");
        if (!log || fprintf(log, "%d %d %d\\n", phase, drive, data) < 0 || fclose(log))
            exit(87);
    }
''')
    io.write_text(code)
    subprocess.run(['make', '-j4', 'CC=cc', 'INFOPANEL=NO', 'WANT_SDL=NO',
                    'MODE=RELEASE', 'DEBUG=', 'ROM_QUALIFY=NO', 'SIM='+str(folder/'cpmsim/cpmsim'), 'all'],
                   cwd=src, check=True, stdout=subprocess.DEVNULL)
    return folder/'cpmsim/cpmsim'


class Probe:
    def __init__(self, guarded):
        self.state = b'stale rejected' if guarded else b'inherited A'

    def exercise(self, x):
        x(b'', suite.recovery.HINT)
        x(b'\r', PROMPT)
        answer = x(b'context\r', PROMPT)
        check(b'DPB refreshed, BDOS mask 00, '+self.state+b', explicit E, direct mask 7F' in answer,
              answer[-400:])
        x(b'exit\r', b'System halted', b'System halted')


def probe(work, args, image, simulator):
    disks = work/'disks'
    shutil.copytree(image, disks)
    report = json.loads((image/'map.json').read_text())
    boot = disks/'drivea.dsk'
    data = bytearray(boot.read_bytes())
    offset = report['saved_map']['record']*128
    data[offset:offset+128] = suite.build.saved_record(
        bytes.fromhex(report['map_id']), bytes(range(15))+b'\xff')
    boot.write_bytes(data)
    for unit, start, marker in [('p', 368640, b'A'), ('e', 0, b'E')]:
        disk = disks/f'drive{unit}.dsk'
        raw = bytearray(disk.read_bytes())
        raw[start:start+128] = marker*128
        disk.write_bytes(raw)
    bios = report['symbols']['gates']['BIOS']
    fixture = ROOT/'tools/fixtures/banked-rc1-context.mac'
    binary, _ = assemble(work, args.assembler, 'context',
                         f'GUARDED EQU {int(args.rc2)}\nBIOS EQU {bios}\n'+fixture.read_text()+hooks(), 256)
    (work/'context.com').write_bytes(binary)
    shutil.copyfile(ROOT/'sdk/banked/diskdefs', work/'diskdefs')

    def copy(*files):
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', *files], cwd=work, check=True)

    copy('disks/driveb.dsk', 'context.com', '31:context.com')
    before = {p: p.read_bytes() for p in disks.glob('drive?.dsk')}
    _, trace, _, _ = suite.reference.console.run_console(
        work, argparse.Namespace(simulator=simulator), report['split'], 'probe', scenario=Probe(args.rc2))
    for path, original in before.items():
        if path.name == 'driveb.dsk':
            check_startup(original, path.read_bytes())
        elif path.name == 'drivee.dsk':
            check(original[:128] == path.read_bytes()[:128], 'E marker changed')
        else:
            check(path.read_bytes() == original, path.name+' changed')
    copy('disks/drivee.dsk', '31:context.dat', 'out')
    output = (work/'out').read_bytes()
    check(output == b'Banked context probe'.ljust(128, b'\0'), 'E record mismatch')
    if simulator != args.simulator:
        check((work/'selection.log').read_text().splitlines() == ['242 4 0'],
              'expected no selection I/O then one physical E read')
    return dict(probe=digest(binary), trace=trace, bdos_mask=0, direct_mask=127,
                inherited='rejected' if args.rc2 else 'A', explicit='E', dpb='same pointer, OFF refreshed')


class Save:
    def exercise(self, x):
        x(b'', suite.recovery.HINT)
        x(b'R', suite.recovery.MENU)
        x(b'M', PROMPT)
        reply = x(b'config /save p=-\r', PROMPT)
        check(b'Saved. Drive changes take effect at cold boot.' in reply, reply[-400:])
        x(b'exit\r', b'System halted', b'System halted')


class Sparse(Controlled):
    def exercise(self, x):
        def checked(command, expected):
            reply = x(command, PROMPT)
            check(expected in reply, reply[-450:])
            return reply

        x(b'', suite.recovery.HINT)
        x(b'R', suite.recovery.MENU)
        # Maintenance mode uses the factory map. Normal boot loads the saved map.
        x(b'B', PROMPT)
        listing = checked(b'config /show\r', b'P:  unassigned')
        check(b'A:  MMF017  unit 15  first track 80' in listing, listing)
        checked(b'dir p:\r', b'INVALID DRIVE')
        checked(b'dir a:\r', b'NO FILE')
        self.run_cases(x)


def trial(work, args, image, isolated=False):
    report = json.loads((image/'map.json').read_text())
    binary = suite.seed(work, args, 'BIOSTEST', image, report)
    disks = work/'disks'
    boot = disks/'drivea.dsk'
    initial = boot.read_bytes()
    check(digest(initial) == report['boot_sha256'], 'boot image changed')
    check((disks/'drivee.dsk').read_bytes() == b'\xe5'*368640, 'expected blank E')
    drive_b = disks/'driveb.dsk'
    original_b = drive_b.read_bytes()
    disk_p = disks/'drivep.dsk'
    orig_p = disk_p.read_bytes()
    other = {f: digest(f.read_bytes()) for f in disks.glob('drive?.dsk')
             if f.name not in ('drivea.dsk', 'driveb.dsk', 'drivee.dsk', 'drivep.dsk')}

    def run(scenario):
        return suite.reference.console.run_console(
            work, args, report['split'], 'sparse', scenario=scenario)[1]

    save = run(Save())
    offset = report['saved_map']['record'] * 128
    slots = bytes(range(15)) + b'\xff'
    record = suite.build.saved_record(bytes.fromhex(report['map_id']), slots)
    expected = initial[:offset]+record+initial[offset+128:]
    check(boot.read_bytes() == expected, 'unexpected saved map')
    scenario = Sparse('BIOSTEST')
    if isolated:
        scenario.cases = (450,)
    trace = run(scenario)
    check(scenario.results['0450'].split()[1:3] == ['P', 'R'], scenario.results)
    check(boot.read_bytes() == expected, 'boot changed after save')
    check_startup(original_b, drive_b.read_bytes())
    # TRANSFERWORK uses BIOS WRITE without first calling BIOS SELDSK.
    # Record the RC1 defect precisely, never accept arbitrary collateral writes.
    start = len(orig_p)//2
    now = disk_p.read_bytes()
    target = orig_p if args.rc2 else orig_p[:start]+bytes(range(128))+orig_p[start+128:]
    check(now == target and (args.rc2 or now != orig_p),
          'unexpected shared A/P contents, review mixed-I/O reproduction')
    for f, before in other.items():
        check(digest(f.read_bytes()) == before, f.name+' changed')
    return dict(binary=binary, boot=digest(initial), saved=digest(expected), save=save,
                trace=trace, cases=scenario.results,
                unexpected_write=None if args.rc2 else dict(logical='A', unit=15, offset=start, length=128,
                                      before=digest(orig_p), after=digest(now)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('workspace', 'suite', 'images', 'simulator'):
        parser.add_argument('--'+arg, type=Path, required=True)
    parser.add_argument('--rc2', action='store_true', help='require stale transfers to fail and A to remain intact')
    args = parser.parse_args()
    for name, value in vars(args).items():
        if isinstance(value, Path):
            setattr(args, name, value.resolve())
    args.assembler = shutil.which('z80asm')
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        observed = observer(Path(tmp), args.simulator)
        for split in ('8000', 'C000'):
            image = args.images/'basic'/suite.build.LETTERS/'abi2'/split
            with tempfile.TemporaryDirectory() as work:
                results[split] = trial(Path(work), args, image)
            with tempfile.TemporaryDirectory() as work:
                baseline = probe(Path(work), args, image, args.simulator)
            with tempfile.TemporaryDirectory() as work:
                check(probe(Path(work), args, image, observed) == baseline, 'observer changed result')
            with tempfile.TemporaryDirectory() as work:
                isolated = trial(Path(work), args, image, isolated=True)
                check(isolated['unexpected_write'] == results[split]['unexpected_write'],
                      'isolated 0450 changed a different record')
                results[split]['isolated_0450'] = isolated['trace']
            results[split]['context'] = dict(baseline, selection_commands=0, control_reads=1)
    results['simulator'] = digest(args.simulator.read_bytes())
    results['status'] = 'HOLD: mixed BDOS/BIOS write reproduced on A'
    if args.rc2:
        results['status'] = 'Mixed transfers rejected. Independent BIOS compatibility failures remain open.'
    print(json.dumps(results, indent=2, sort_keys=True))
