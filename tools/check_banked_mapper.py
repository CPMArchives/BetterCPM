#!/usr/bin/env python3
"""Exercise the interactive cpmsim recovery console with a separate CCS or MMF055 mapper."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import build_banked as build
import check_banked_installation as installation
import check_banked_recovery_console as recovery
import check_banked_reference as reference
import install_banked as installer
from check_banked_calls import check, digest

START = installer.MAPPER_RECORD * 128
END = START + installer.MAPPER_LENGTH


class Repair:
    """Change one required component on a disposable disk at the raw prompt."""
    def __init__(self, path, clean, ansi, *, fdf=False):
        self.path, self.clean, self.ansi = path, clean, ansi
        self.start = installer.FDF_RECORD*128 if fdf else START
        self.end = self.start + installer.FDF_LENGTH if fdf else END
        self.reason = b'Required FDF failed' if fdf else b'Mapper failed'
        self.current = clean
        self.replace(bytes(self.end-self.start))

    def replace(self, slot):
        check(self.path.read_bytes() == self.current, 'guest changed boot media')
        check(len(slot) == self.end-self.start, 'wrong repair length')
        with self.path.open('r+b') as stream:
            stream.seek(self.start)
            stream.write(slot)
        self.current = self.clean[:self.start] + slot + self.clean[self.end:]

    def exercise(self, exchange):
        menu = recovery.ANSI_MENU if self.ansi else recovery.MENU
        exchange(b'', recovery.HINT)
        failure = self.reason + b'\r\n' + recovery.STACK
        check(exchange(b'\r', menu) == recovery.TITLE + failure + menu, 'missing component accepted')
        if self.ansi:
            menu = recovery.OFF_MENU
            exchange(b'S', menu)
        prefix = b'B: unit 3\r\nStartup '
        normal = prefix + b'enabled\r\n'
        check(exchange(b'V', menu) == normal + failure + menu, 'verify accepted empty slot')
        check(exchange(b'M', menu) == prefix + b'skipped\r\n' + failure + menu,
              'minimal boot bypassed required component')
        slot = self.clean[self.start:self.end]
        self.replace(slot)
        passed = normal + b'Checks passed\r\n' + recovery.STACK
        check(exchange(b'V', menu) == passed + menu, 'verify after repair')
        # Damage padding after verify. Boot must reread the entire slot.
        self.replace(slot[:-1] + bytes([slot[-1] ^ 1]))
        check(exchange(b'B', menu) == normal + failure + menu, 'stale component accepted')
        events = [b'Normal boot', self.reason, b'Verify', self.reason,
                  b'Minimal boot', self.reason,
                  b'Verify', b'Checks passed', b'Normal boot', self.reason]
        recovery.check_menu_log(exchange, events, menu)
        self.replace(slot)
        events.extend([b'Normal boot', b'Checks passed'])
        if self.ansi:
            events.append(b'ANSI skipped, using basic console')
        events.append(b'Starting CCP')
        prompt = reference.console.prompt()
        reply = exchange(b'B', prompt)
        check(reply.startswith(passed + b'\r\n') and reply.count(installation.BANNER) == 1 and
              reply.count(b'Minimal B disk.') == 1, 'repaired boot or startup command failed')
        exchange(b'stat log\r', b'stat log \r\n' + recovery.log_text(events) + prompt)
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


class Fixture(build.Builder):
    """Build only the deliberately incompatible or instrumented test images."""
    def __init__(self, *args, fault, **kwargs):
        super().__init__(*args, **kwargs)
        self.fault = fault

    def assemble(self, name, *args, **kwargs):
        if name == 'recovery' and self.fault == 'fdf-full':
            # Force the actual error string up against the first log instruction.
            code, _ = super().assemble(name, *args, **kwargs)
            gap = build.LOG_BASE - build.RECOVERY_BASE - len(code)
            source = (build.BANK / 'recovery.mac').read_text()
            check(source.count('FDFERR:') == 1 and gap >= 0, 'unexpected FDF dialogue')
            kwargs['source'] = source.replace('FDFERR:', build.directives(bytes([0xa5])*gap) + '\nFDFERR:')
        if name == 'fdf-check' and self.fault == 'fdf-read':
            kwargs['FDFPOS'] = build.position(installer.SIZE//128)
        if name == 'fdf' and self.fault == 'fdf-query':
            body = kwargs['includes']['fdf-map.inc']
            check(body.count('LD HL,04644H') == 1, 'unexpected FDF query')
            kwargs['includes']['fdf-map.inc'] = body.replace('LD HL,04644H', 'LD HL,0')
        if name == 'fdf' and self.fault == 'fdf-trace':
            # Operation 0 returns through FD_QUERY. Only operation 1 can
            # emit the marker, once, before mapping the first record.
            includes = kwargs['includes']
            check(includes['fdf-map.inc'].count('FD_MAP:') == 1, 'FDF mapping entry drift')
            includes['fdf-map.inc'] = includes['fdf-map.inc'].replace('FD_MAP:', """FD_MAP:
        LD A,(MARKED)
        OR A
        JR NZ,CONTINUE
        LD A,'~'
        LD (MARKED),A
        OUT (1),A
CONTINUE:""")
            includes['fdf-size.inc'] += '\nMARKED: DB 0\n'
        if name == 'recovery' and not self.fault.startswith('fdf-'):
            if self.fault == 'read':
                kwargs['MAPPOS'] = build.position(installer.SIZE//128)
            else:
                kwargs[self.fault] ^= 1
        return super().assemble(name, *args, **kwargs)


class Automatic:
    """Take the normal cold path on unit 3 with the saved command disabled."""
    def __init__(self, ansi):
        self.ansi = ansi

    def exercise(self, exchange):
        exchange(b'', recovery.HINT)
        if not self.ansi:
            prompt = reference.console.prompt()
            check(exchange(b'\r', prompt) == installation.BANNER + prompt, 'automatic boot')
            recovery.exercise_ccp(exchange, True)
            return
        row = recovery.AnsiConsole.row
        prompt = row(b'B31> _ ') + row(b'B31> ')
        check(exchange(b'\r', prompt).startswith(row(installation.BANNER.splitlines()[0])),
              'automatic ANSI boot')
        for command, result in ((b'big', b'62 KiB COM passed'), (b'b0:xl', b'FILE WILL NOT FIT'),
                                (b'big', b'62 KiB COM passed')):
            check(row(result) in exchange(command + b'\r', prompt), 'ANSI TPA boundary')
        exchange(b'exit\r', b'\r\nSystem halted', b'System halted')


class Refused:
    def __init__(self, ansi, reason=b'Mapper'):
        self.menu = recovery.ANSI_MENU if ansi else recovery.MENU
        self.reason = reason

    def exercise(self, exchange):
        exchange(b'', recovery.HINT)
        expected = recovery.TITLE + self.reason + b' failed\r\n' + recovery.STACK + self.menu
        check(exchange(b'\r', self.menu) == expected, 'invalid startup accepted')
        exchange(b'H', b'\r\nSystem halted', b'System halted')


class Submit:
    def __init__(self, ansi, trace=False):
        self.ansi = ansi
        self.trace = trace

    def exercise(self, exchange):
        exchange(b'', recovery.HINT)
        if self.ansi:
            row = recovery.AnsiConsole.row
            prompt = row(b'B31> _ ') + row(b'B31> ')
        else:
            row = bytes
            prompt = reference.console.prompt()
        reply = exchange(b'\r', prompt)
        check(reply.count(b'~') == int(self.trace), 'unexpected FDF conversion trace')
        check(reply.count(row(b'B31> B0:INFO')) == 1 and
              reply.count(row(installation.INFO.splitlines()[0])) == 1, 'saved command failed')
        exchange(b'exit\r', b'\r\nSystem halted', b'System halted')


def after_submit(data):
    # MMF055 has three reserved 4096-byte tracks. The five seed entries
    # occupy slots 0..4 and blocks 1..10. Block 11 starts at logical
    # sector 8 on track 8, which maps to physical sector ID 3 (one-based).
    expected = bytearray(data)
    entry = 3*4096 + 5*32
    record = 8*4096 + 2*256
    check(expected[entry:entry+32] == b'\xe5'*32 and expected[record:record+128] == b'\xe5'*128,
          'MMF055 seed placement changed')
    expected[entry:entry+32] = b'\xe5$$$     SUB\0\0\0\1\x0b'.ljust(32, b'\0')
    expected[record:record+128] = b'\x07B0:INFO\0$'.ljust(128, b'\x1a')
    return expected


def transfer_limits(args, work, demo, data):
    """Copy the existing boundary programs between real disk formats with cpmtools."""
    builder = build.Builder(args.workspace, work, args.assembler)
    builder.write_diskdefs()
    for name, count in [('big.com', 496), ('xl.com', 497)]:
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', str(demo.resolve()), '0:'+name, name],
                       cwd=work, check=True)
        check((work / name).stat().st_size == count*128, 'wrong test program size')
    builder.format = build.fdf_format.select_fdf(build.ROOT / 'metadata/DISK.FDF', installer.FDF_FORMAT)
    builder.write_diskdefs()
    target = work / 'limits.dsk'
    target.write_bytes(data)
    for name in ('big.com', 'xl.com'):
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', target.name, name, '0:'+name],
                       cwd=work, check=True)
    return target.read_bytes()


def qualify(args, work, variant, abi, split):
    tail = Path(variant) / f'abi{abi}' / f'{split:04X}'
    source = args.images / tail
    ansi = variant == 'ansi'
    boot = (source / 'drivea.dsk').read_bytes()
    data = (source / 'driveb.dsk').read_bytes()
    report = json.loads((source / 'map.json').read_text())
    check(report['abi'] == abi and report['split'] == split and report['recovery']['variant'] == variant
          and report['recovery']['separate_mapper'] and installer.select(boot, report) == boot,
          'wrong separate mapper profile')
    parts = report['components']
    fmt = report['storage']['drives']['B']['format']
    check(fmt == (installer.FDF_FORMAT if args.fdf else installer.FORMAT), 'wrong data format')
    extra = ('fdf', 'fdf-space', 'fdf-check') if args.fdf else ()
    for name in ('mapper', 'mapper-space', 'offset', 'flag', *extra):
        incomplete = dict(report, components=dict(parts), recovery=dict(report['recovery']))
        if name == 'offset':
            incomplete['components']['mapper'] = dict(parts['mapper'], offset=START+128)
        elif name == 'flag':
            del incomplete['recovery']['separate_mapper']
        else:
            del incomplete['components'][name]
        try:
            installer.select(boot, incomplete)
        except ValueError:
            continue
        raise AssertionError('installer accepted invalid mapper profile: ' + name)
    traces = {}
    recovery.installed_trial(args, work, source, boot, data, report, traces)

    def run(case, image, scenario, disk=None, expected=None):
        root = work / case
        disks = root / 'disks'
        disks.mkdir(parents=True)
        raw = disks / 'drivea.dsk'
        raw.write_bytes(image)
        if disk is not None:
            (disks / 'drived.dsk').write_bytes(disk)
        _, traces[case], _, _ = reference.console.run_console(root, args, split, case, scenario=scenario(raw))
        check(raw.read_bytes() == image, 'unexpected raw writes')
        if disk is not None:
            check((disks / 'drived.dsk').read_bytes() == (disk if expected is None else expected),
                  'unexpected B: writes on ' + case)

    installed = installer.select(boot, report, 3, 'B0:INFO')
    run('repair', installed, lambda path: Repair(path, installed, ansi), data)
    demo = args.demo / f'abi{abi}' / f'{split:04X}' / 'driveb.dsk'
    faults = ['read', 'MAPINFO', 'MAPTABLE']
    details = {}
    if args.fdf:
        run('fdf-repair', installed, lambda path: Repair(path, installed, ansi, fdf=True), data)
        run('submit', installer.select(boot, report, 3), lambda _: Submit(ansi), data, after_submit(data))
        mismatch = bytearray(boot)
        mismatch[installer.OFFSET:installer.OFFSET+128] = installer.record(bytes.fromhex(report['map_id']), abi, 1)
        run('ccs-record', mismatch, lambda _: Refused(ansi, b'Installation'))
        faults.extend(['fdf-read', 'fdf-query', 'fdf-trace', 'fdf-full'])
        media = transfer_limits(args, work, demo, data)
        details.update(fdf=parts['fdf']['sha256'], submitted=digest(after_submit(data)), limits=digest(media))
    else:
        media = demo.read_bytes()
    run('limits', installer.select(boot, report, 3, ''), lambda _: Automatic(ansi), media)
    for fault in faults:
        fixture = Fixture(args.workspace, work, args.assembler, recovery=True, monitor=ansi,
                          separate_mapper=True, fault=fault, data_format=fmt)
        trial = fixture.build(abi, split, 'B0:SUBMIT STARTUP', installable=True)
        check(fixture.disk[START:END] == boot[START:END], 'fault fixture changed mapper')
        if fault == 'fdf-full':
            raw = trial['components']['recovery']
            end = raw['offset'] + raw['dialogue_bytes']
            check(raw['dialogue_free'] == 0 and fixture.disk[:end].endswith(b'Required FDF\0'),
                  'FDF error does not reach log boundary')
            full = installer.select(bytes(fixture.disk), trial, 3, 'B0:INFO')
            run(fault, full, lambda path: Repair(path, full, ansi, fdf=True), data)
            check(traces[fault] == traces['fdf-repair'], 'full dialogue changed recovery')
            continue
        if fault == 'fdf-trace':
            run(fault, installer.select(bytes(fixture.disk), trial, 3), lambda _: Submit(ansi, True),
                data, after_submit(data))
            continue
        reason = b'Required FDF' if fault.startswith('fdf-') else b'Mapper'
        run(fault, bytes(fixture.disk), lambda _: Refused(ansi, reason))
    return dict(boot=digest(boot), mapper=digest(boot[START:END]), data=digest(data),
                dialogue=parts['recovery']['dialogue_bytes'], free=parts['recovery']['dialogue_free'],
                log=parts['recovery']['log_bytes'],
                traces=traces, **details)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--images', type=Path, required=True, help='basic/ and ansi/ separate mapper sets')
    parser.add_argument('--demo', type=Path, required=True)
    parser.add_argument('--fdf', action='store_true', help='test the MMF055 profile and required FDF service')
    parser.add_argument('--simulator', type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    if not args.assembler:
        parser.error('z80asm required')
    control = reference.receipt('reference-build')
    for name in ('assembler', 'simulator'):
        path = getattr(args, name).resolve()
        setattr(args, name, path)
        check(digest(path.read_bytes()) == control[name + '_sha256'], name + ' drift')
    profiles = {}
    with tempfile.TemporaryDirectory() as folder:
        for variant in build.RECOVERY_VARIANTS:
            for abi in (1, 2):
                for split in (0x8000, 0xc000):
                    key = f'{variant}/abi{abi}/{split:04X}'
                    work = Path(folder) / key
                    work.mkdir(parents=True)
                    profiles[key] = qualify(args, work, variant, abi, split)
    sources = {name: digest((build.ROOT / name).read_bytes()) for name in (
        'tools/build_banked.py', 'tools/install_banked.py', 'tools/check_banked_mapper.py',
        'tools/check_banked_recovery_console.py', 'src/banked/recovery-boot.mac', 'src/banked/recovery.mac',
        'src/banked/startup-events.inc', 'src/banked/startup-report.inc', 'src/platform/z80pack/disk.mac')}
    if args.fdf:
        for name in ('src/banked/fdf.mac', 'src/banked/fdf-check.mac', 'src/rsx/fdf.mac',
                     'src/banked/install.mac', 'metadata/DISK.FDF'):
            sources[name] = digest((build.ROOT / name).read_bytes())
    print(json.dumps(dict(sources=sources, profiles=profiles), indent=2))


if __name__ == '__main__':
    main()
