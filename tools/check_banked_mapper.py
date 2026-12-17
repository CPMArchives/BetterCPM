#!/usr/bin/env python3
"""Exercise the interactive cpmsim recovery console with a separate CCS mapper."""
import argparse
import json
from pathlib import Path
import shutil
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
    """Change only the mapper records on a disposable disk at the raw prompt."""
    def __init__(self, path, clean, ansi):
        self.path, self.clean, self.ansi = path, clean, ansi
        self.current = clean
        self.replace(bytes(END-START))

    def replace(self, slot):
        check(self.path.read_bytes() == self.current, 'guest changed boot media')
        check(len(slot) == END-START, 'wrong repair length')
        with self.path.open('r+b') as stream:
            stream.seek(START)
            stream.write(slot)
        self.current = self.clean[:START] + slot + self.clean[END:]

    def exercise(self, exchange):
        menu = recovery.ANSI_MENU if self.ansi else recovery.MENU
        exchange(b'', recovery.HINT)
        failure = b'Mapper failed\r\n' + recovery.STACK
        check(exchange(b'\r', menu) == recovery.TITLE + failure + menu, 'missing mapper accepted')
        if self.ansi:
            menu = recovery.OFF_MENU
            exchange(b'S', menu)
        prefix = b'B: unit 3\r\nStartup '
        normal = prefix + b'enabled\r\n'
        check(exchange(b'V', menu) == normal + failure + menu, 'verify accepted empty mapper')
        check(exchange(b'M', menu) == prefix + b'skipped\r\n' + failure + menu,
              'minimal boot bypassed mapper')
        slot = self.clean[START:END]
        self.replace(slot)
        passed = normal + b'Checks passed\r\n' + recovery.STACK
        check(exchange(b'V', menu) == passed + menu, 'verify after repair')
        # Damage padding alone after a successful verify. Boot must reread all eight records.
        self.replace(slot[:-1] + bytes([slot[-1] ^ 1]))
        check(exchange(b'B', menu) == normal + failure + menu, 'stale mapper accepted')
        events = [b'Normal boot', b'Mapper failed', b'Verify', b'Mapper failed',
                  b'Minimal boot', b'Mapper failed',
                  b'Verify', b'Checks passed', b'Normal boot', b'Mapper failed']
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


class Fault(build.Builder):
    """Change one loader expectation while preserving the mapper bytes and CRC."""
    def __init__(self, *args, fault, **kwargs):
        super().__init__(*args, **kwargs)
        self.fault = fault

    def assemble(self, name, *args, **kwargs):
        if name == 'recovery':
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
    def __init__(self, ansi):
        self.menu = recovery.ANSI_MENU if ansi else recovery.MENU

    def exercise(self, exchange):
        exchange(b'', recovery.HINT)
        expected = recovery.TITLE + b'Mapper failed\r\n' + recovery.STACK + self.menu
        check(exchange(b'\r', self.menu) == expected, 'mapper with wrong table accepted')
        exchange(b'H', b'\r\nSystem halted', b'System halted')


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
    for name in ('mapper', 'mapper-space', 'offset', 'flag'):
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

    def run(case, image, scenario, disk=None):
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
            check((disks / 'drived.dsk').read_bytes() == disk, 'unexpected B: writes')

    installed = installer.select(boot, report, 3, 'B0:INFO')
    run('repair', installed, lambda path: Repair(path, installed, ansi), data)
    demo = (args.demo / f'abi{abi}' / f'{split:04X}' / 'driveb.dsk').read_bytes()
    run('limits', installer.select(boot, report, 3, ''), lambda _: Automatic(ansi), demo)
    for fault in ('read', 'MAPINFO', 'MAPTABLE'):
        fixture = Fault(args.workspace, work, args.assembler, recovery=True, monitor=ansi,
                        separate_mapper=True, fault=fault)
        fixture.build(abi, split, 'B0:SUBMIT STARTUP', installable=True)
        check(fixture.disk[START:END] == boot[START:END], 'fault fixture changed mapper')
        run(fault, bytes(fixture.disk), lambda _: Refused(ansi))
    return dict(boot=digest(boot), mapper=digest(boot[START:END]), data=digest(data),
                dialogue=parts['recovery']['dialogue_bytes'], log=parts['recovery']['log_bytes'],
                traces=traces)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--images', type=Path, required=True, help='basic/ and ansi/ separate mapper sets')
    parser.add_argument('--demo', type=Path, required=True)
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
        'tools/check_banked_recovery_console.py', 'src/banked/recovery.mac',
        'src/banked/startup-events.inc', 'src/banked/startup-report.inc', 'src/platform/z80pack/disk.mac')}
    print(json.dumps(dict(sources=sources, profiles=profiles), indent=2))


if __name__ == '__main__':
    main()
