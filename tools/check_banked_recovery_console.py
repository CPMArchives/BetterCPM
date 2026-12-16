#!/usr/bin/env python3
"""Boot a disposable raw recovery front end on Stage 5B installation images."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import build_banked as build
import check_banked_installation as installation
import check_banked_reference as reference
import install_banked as installer
from check_banked_calls import check, digest

BASE = 0x7000
RECORD = build.CCP_RECORD + build.CCP_COUNT
HINT = b'\r\nR for recovery, Enter to boot\r\n'
MENU = b'\r\n[V]erify  [B]oot  [R]estart  [H]alt > '
TITLE = b'BetterCP/M recovery - raw unit 0\r\n'
STACK = b'Stack bytes (hex) 06'


def prepare(args, folder, source):
    report = json.loads((source / 'map.json').read_text())
    boot = (source / 'drivea.dsk').read_bytes()
    check(installer.select(boot, report) == boot, 'installation mismatch')
    builder = build.Builder(args.workspace, folder, args.assembler)
    first = dict(RECBASE=BASE, RECPOS=build.position(RECORD))
    _, symbols = builder.assemble('recovery-boot', 0, RECLEN=128, RECCRC=0, **first)
    cold = (build.BANK / 'install.mac').read_text()
    platform = (build.PLATFORM / 'biosplat.inc').read_text()
    system = build.SRC / 'system'
    shared = {
        'input.inc': build.section(platform, 'PL_CONST:', 'PL_CONOT:'),
        'check-install.inc': build.section(cold, '        XOR A', '        ; All four slots'),
        'match.inc': build.section(cold, 'MATCH:', '        END'),
        'map.inc': build.directives(bytes.fromhex(report['map_id'])),
        'command-record.inc': (system / 'command-record.inc').read_text(),
        'sum.inc': build.section((system / 'pds-directory.inc').read_text(), 'PW_SUM256:'),
    }
    spans = {}
    for name, record, count in [('ndr', build.NDR_RECORD, 4),
                                ('ccp', build.CCP_RECORD, build.CCP_COUNT),
                                ('core', 1, (build.CORE_END - 256) // 128)]:
        if name != 'core':
            part = report['components'][name]
            check((part['offset'], part['capacity']) == (record*128, count*128), name)
            spans[name.upper() + 'POS'] = build.position(record)
        check(0 < count < 256 and 0x100 + count*128 <= BASE-64, 'staging overflow')
        spans[name.upper() + 'COUNT'] = count
        spans[name.upper() + 'CRC'] = build.crc(boot[record*128:(record+count)*128])
    code, _ = builder.assemble('recovery', BASE, includes=shared, RECBASE=BASE, STAGE=0x100,
                               RECORDPOS=build.position(installer.OFFSET // 128),
                               BCSTPOS=build.position(build.STARTUP), LY_SYS=installer.BASE,
                               ABI=report['abi'], **build.select(symbols, 'READ CRC16 FAIL'), **spans)
    padded = code + bytes(-len(code) % 128)
    check(len(padded) <= 8*128, 'recovery exceeds eight reserved records')
    loader, final = builder.assemble('recovery-boot', 0, RECLEN=len(padded),
                                     RECCRC=build.crc(padded), **first)
    for key in ('READ', 'CRC16', 'FAIL'):
        check(symbols[key] == final[key], 'reader moved')
    start = RECORD * 128
    end = start + len(padded)
    check(end <= installer.OFFSET and not any(boot[start:end]), 'occupied recovery records')
    for part in report['components'].values():
        check(part['offset'] >= end or part['offset'] + part['capacity'] <= start,
              'recovery overlaps an allocated slot')
    check(len(loader) <= 128, 'boot sector overflow')
    image = loader.ljust(128, b'\0') + boot[128:start] + padded + boot[end:]
    return image, report, dict(loader_bytes=len(loader), dialogue_bytes=len(code),
                               records=len(padded)//128, first_record=RECORD, image=digest(image))


def damaged(image, parts):
    for name, raw, _ in installation.faults(image, parts):
        yield name, raw, 'NDR' if name == 'missing-ndr' else 'Installation'
    for name, step in [('startup', 'Startup'), ('ccp', 'CCP'), ('mapper', 'Core')]:
        raw = bytearray(image)
        raw[parts[name]['offset']] ^= 1
        yield 'damaged-' + name, bytes(raw), step


class Dialogue:
    def __init__(self, case, step=None, correction=None, limits=False):
        self.case = case
        self.step = step
        self.correction = correction
        self.limits = limits

    def exercise(self, exchange):
        exchange(b'', HINT)
        if self.step and not self.correction:
            failure = TITLE + self.step.encode() + b' failed\r\n' + STACK + MENU
            # Let the missing provider time out unaided. Accelerate the
            # other faults with Enter through the same automatic path.
            key = b'' if self.case == 'missing-ndr' else b'\r'
            check(exchange(key, MENU if key else failure) == failure, 'wrong failure stage')
        else:
            check(exchange(b'r', MENU) == TITLE + MENU, 'late recovery request')
        check(exchange(b'?', MENU) == MENU, 'unexpected recovery action')
        if self.step:
            for key in (b'v', b'B'):
                reply = exchange(key, MENU)
                check(self.step.encode() + b' failed\r\n' in reply and
                      b'Checks passed' not in reply and installation.BANNER not in reply,
                      'failed to block ' + self.step)
            if not self.correction:
                exchange(b'h', b'\r\nSystem halted', b'System halted')
                return
            # The harness replaces a damaged setting on a disposable copy.
            # The guest itself never writes the boot disk.
            path, clean = self.correction
            self.replace_setting(path, clean)

        status = (b'B: unit 3\r\nStartup disabled' if self.limits else
                  b'B: unit 1\r\nStartup enabled')
        passed = status + b'\r\nChecks passed\r\n' + STACK + b'\r\n'
        check(exchange(b'V', MENU) == passed + MENU[2:], 'verification or stack drift')
        if self.correction:
            # The operator's last verification must not authorize a later boot.
            changed = bytearray(clean)
            changed[installer.OFFSET+126] ^= 1
            self.replace_setting(path, changed)
            check(exchange(b'B', MENU) == b'Installation failed\r\n' + STACK + MENU,
                  'stale verification reused')
            self.replace_setting(path, clean)
        prompt = reference.console.prompt()
        text = b'' if self.limits else b'\r\nB31> B0:INFO\r\n' + installation.INFO
        check(exchange(b'b', prompt) == passed + installation.BANNER + text + prompt,
              'unexpected boot transcript')
        if self.limits:
            exchange(b'big\r', b' \r\n62 KiB COM passed\r\n' + prompt)
            exchange(b'b0:xl\r', b' \r\n\r\nFILE WILL NOT FIT\r\n' + prompt)
            exchange(b'big\r', b' \r\n62 KiB COM passed\r\n' + prompt)
        else:
            reply = exchange(b'info\r', prompt)
            check(reply.count(installation.INFO) == 1 and b'B0:INFO' not in reply
                  and TITLE not in reply, 'startup repeated')
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')

    @staticmethod
    def replace_setting(path, image):
        with path.open('r+b') as stream:
            stream.seek(installer.OFFSET)
            stream.write(image[installer.OFFSET:installer.OFFSET+128])


class Automatic:
    def __init__(self, case):
        self.case = case

    def exercise(self, exchange):
        prompt = reference.console.prompt()
        started = installation.BANNER + b'\r\nB31> B0:INFO\r\n' + installation.INFO + prompt
        if self.case == 'unattended':
            begin = time.monotonic()
            exchange(b'', HINT + started)
            check(time.monotonic() - begin >= 0.5, 'startup skipped the request window')
        else:
            exchange(b'', HINT)
            if self.case == 'restart':
                for key in (b'R', b'\x1b', b'\x03'):
                    check(exchange(key, MENU) == TITLE + MENU, 'early request failed')
                    check(exchange(b'R', HINT) == HINT, 'restart failed')
            check(exchange(b'\r', prompt) == started, 'automatic startup changed')
        reply = exchange(b'info\r', prompt)
        check(reply.count(installation.INFO) == 1 and HINT not in reply and
              installation.BANNER not in reply and b'B0:INFO' not in reply, 'cold entry repeated')
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


class Reload:
    """A restart must reread the dialogue, even after a failed check."""
    def __init__(self, path):
        self.path = path

    def exercise(self, exchange):
        exchange(b'', HINT)
        check(exchange(b'r', MENU) == TITLE + MENU, 'request did not precede checks')
        check(exchange(b'V', MENU) == b'B: unit 1\r\nStartup enabled\r\nNDR failed\r\n'
              + STACK + MENU, 'lost diagnostic without OS components')
        with self.path.open('r+b') as stream:
            stream.seek(RECORD*128)
            stream.write(b'\0')
        exchange(b'R', b'!\r\nSystem halted', b'System halted')


def qualify(args, work, key, label, pins):
    source = args.images / key / label
    work.mkdir(parents=True)
    image, report, stats = prepare(args, work, source)
    check(key == f"abi{report['abi']}" and label == f"{report['split']:04X}", 'wrong profile')
    data = (source / 'driveb.dsk').read_bytes()
    check(digest(data) == report['data_sha256'] == pins['data_sha256'], 'data disk drift')
    traces = {}

    def run(name, boot, step=None, correct=False, limits=False):
        root = work / name
        disks = root / 'disks'
        disks.mkdir(parents=True)
        path = disks / 'drivea.dsk'
        path.write_bytes(boot)
        # Fault-only probes have no filesystem disk attached.
        if limits:
            disk = disks / 'drived.dsk'
            demo = (args.demo / key / label / 'driveb.dsk').read_bytes()
            disk.write_bytes(demo)
        elif not step or correct:
            disk = disks / 'driveb.dsk'
            disk.write_bytes(data)
        if name in ('unattended', 'enter', 'restart'):
            scenario = Automatic(name)
        else:
            scenario = Dialogue(name, step, (path, image) if correct else None, limits)
        _, trace, _, _ = reference.console.run_console(
            root, args, int(label, 16), name, scenario=scenario)
        check(path.read_bytes() == (image if correct else boot), 'boot media changed')
        if limits:
            check(disk.read_bytes() == demo, 'demo disk changed')
        elif not step or correct:
            check(digest(disk.read_bytes()) == pins['minimal']['after_sha256'], 'unexpected writes')
        traces[name] = trace

    for name in ('enter', 'restart', 'unattended', 'submit'):
        run(name, image)
    for name, raw, step in damaged(image, report['components']):
        run(name, raw, step)
        if name == 'crc':
            run('retry', raw, step, correct=True)
    # Change only the two settings, leaving the recovery code untouched.
    selected = installer.select((source / 'drivea.dsk').read_bytes(), report, 3, '')
    run('limits', image[:installer.OFFSET] + selected[installer.OFFSET:], limits=True)
    broken = bytearray(image)
    broken[RECORD*128] ^= 1
    disks = work / 'broken' / 'disks'
    disks.mkdir(parents=True)
    (disks / 'drivea.dsk').write_bytes(broken)
    proc = subprocess.run([args.simulator, '-z', '-m', '00', '-d', 'disks'], cwd=disks.parent,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=10, check=True)
    check(b'!\r\nSystem halted' in proc.stdout and TITLE not in proc.stdout and
          (disks / 'drivea.dsk').read_bytes() == broken, 'bad recovery image')
    # Disable the core (including the mapper and monitor), NDR and CCP
    # together. Only sector zero, recovery and the two settings survive.
    bare = bytearray(image)
    bare[128:RECORD*128] = bytes((RECORD-1)*128)
    path = disks / 'drivea.dsk'
    path.write_bytes(bare)
    _, traces['reload'], _, _ = reference.console.run_console(
        disks.parent, args, int(label, 16), 'reload', scenario=Reload(path))
    bare[RECORD*128] = 0
    check(path.read_bytes() == bare, 'restart wrote boot media')
    if args.export:
        dest = work / 'export'
        dest.mkdir()
        (dest / 'drivea.dsk').write_bytes(image)
        (dest / 'driveb.dsk').write_bytes(data)
    return dict(stats, stack_bytes=6, damaged_dialogue='!', transcripts=traces)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--images', type=Path, required=True, help='fresh --installable builds')
    parser.add_argument('--demo', type=Path, required=True, help='reference checker export')
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--simulator', type=Path, required=True)
    parser.add_argument('--export', type=Path, help='save interactive trial disks to a new directory')
    args = parser.parse_args()
    if not args.assembler:
        parser.error('z80asm required')
    args.simulator = args.simulator.resolve()
    args.assembler = args.assembler.resolve()
    control = reference.receipt('reference-build')
    check(digest(args.simulator.read_bytes()) == control['simulator_sha256'], 'simulator drift')
    check(digest(args.assembler.read_bytes()) == control['assembler_sha256'], 'assembler drift')
    profiles = {}
    with tempfile.TemporaryDirectory() as folder:
        for key in ('abi1', 'abi2'):
            for label in ('8000', 'C000'):
                profiles[f'{key}/{label}'] = qualify(args, Path(folder) / key / label, key, label,
                                                     control['reference'][key]['profiles'][label])
        if args.export:
            args.export.mkdir(parents=True)
            for profile in profiles:
                shutil.copytree(Path(folder) / profile / 'export', args.export / profile / 'disks')
    sources = {name: digest((build.ROOT / name).read_bytes()) for name in (
        'src/banked/recovery-boot.mac', 'src/banked/recovery.mac', 'src/banked/install.mac',
        'src/banked/reader.inc', 'src/banked/crc.inc', 'src/system/pds-directory.inc',
        'src/system/command-record.inc', 'src/platform/z80pack/biosplat.inc',
        'tools/check_banked_recovery_console.py', 'tools/check_banked_installation.py',
        'tools/build_banked.py', 'tools/install_banked.py')}
    print(json.dumps(dict(sources=sources, profiles=profiles), indent=2))


if __name__ == '__main__':
    main()
