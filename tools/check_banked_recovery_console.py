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
HINT = b'\r\nR: recovery  Enter: boot\r\n'
MENU = b'\r\n[V]erify [B]oot [M]inimal [L]og [R]estart [H]alt > '
ANSI_MENU = MENU[:-2] + b'[S] ANSI=on > '
OFF_MENU = MENU[:-2] + b'[S] ANSI=off > '
TITLE = b'BetterCP/M recovery\r\n'
STACK = b'Stack (hex) 06'


def prepare(args, folder, source, *, pause=False, builder_class=build.Builder, monitor=False):
    report = json.loads((source / 'map.json').read_text())
    boot = (source / 'drivea.dsk').read_bytes()
    check(installer.select(boot, report) == boot, 'installation mismatch')
    # Relink the CCP and its normal checksums for this trial only. Keep
    # the source profile and command, with a distinct installation ID.
    command = build.startup_record.parse(boot[installer.OFFSET+128:], system_base=installer.BASE)
    builder = builder_class(args.workspace, folder, args.assembler, recovery=True, monitor=monitor)
    trial = builder.build(report['abi'], report['split'], command, installable=True)
    trial['data_sha256'] = digest(builder.data_disk())
    check(trial['data_sha256'] == report['data_sha256'], 'relinked data disk drift')
    check(trial['storage'] == report['storage'] and
          builder.disk[installer.OFFSET+128:] == boot[installer.OFFSET+128:], 'settings drift')
    boot, report = bytes(builder.disk), trial
    check(installer.select(boot, report) == boot, 'recovery installation mismatch')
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
                               ABI=report['abi'], SKIPCMD=build.SKIP_CMD, PAUSE=int(pause),
                               HASANSI=int(monitor), SKIPMON=build.SKIP_MON,
                               **build.select(symbols, 'READ CRC16 FAIL RELOAD'),
                               **build.select(builder.log, 'LGINIT LGSHOW LGADD'), **spans)
    check(BASE + len(code) <= build.LOG_BASE, 'dialogue overlaps startup log')
    payload = code.ljust(build.LOG_BASE-BASE, b'\0') + builder.log_code
    padded = payload + bytes(-len(payload) % 128)
    check(BASE + len(padded) <= build.MON_BASE, 'recovery overlaps ANSI')
    loader, final = builder.assemble('recovery-boot', 0, RECLEN=len(padded),
                                     RECCRC=build.crc(padded), **first)
    check(final['RELOAD'] == build.RELOAD, 'loader retry entry moved')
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
    stats = dict(loader_bytes=len(loader), dialogue_bytes=len(code), log_bytes=len(builder.log_code), records=len(padded)//128,
                 first_record=RECORD, image=digest(image), ccp_bytes=report['components']['ccp']['size'],
                 skip_address=report['components']['skip-command']['address'])
    return image, boot, report, stats


def stat_disk(args, work, report, image):
    """Assemble the real STAT parser with matched Banked MEM and LOG clients."""
    from types import SimpleNamespace
    import banked_console_mem as mem

    parts, symbols = report['components'], report['symbols']
    gates = symbols['gates']
    layout = SimpleNamespace(sym=gates, os=bytes(parts['os']['size']),
                             rsx=bytes(parts['provider']['size']))
    sizes = dict(ndr_abi=report['abi'], ccp=parts['ccp']['size'], bdos=parts['bdos']['size'])
    header, body = mem.listing(layout, (build.LAYOUT, None, symbols['ccp']), sizes, report['split'])
    tag = bytes.fromhex(report['map_id'])
    # The live BIOS vectors begin at the common gateway in the linked image.
    start = parts['common']['offset']
    jumps = image[start:start+78]
    tables = ''
    for label, block in [('BMJUMPS', jumps), ('BMIDS', tag*2),
                         ('BMLOW', header+b'$'), ('BMBODY', body+b'$')]:
        tables += label + ':\n' + build.directives(block) + '\n'
    client = build.section(mem.CLIENT.read_text(), 'MEMREPORT:', '        LD DE,BMLOW')
    client += '        INCLUDE stat-log.inc\n' + tables
    source = (build.SRC / 'utilities/stat.mac').read_text()
    source = source.replace(build.section(source, 'MEMREPORT:', 'MEMBAD:'), client)
    source = source.replace('        CALL    ISMEM\n', """        LD DE,LGKEY
        LD C,3
        CALL ISEXACT
        JR NZ,LGOTHER
        LD A,1
        LD (LGMODE),A
        JP MEMREPORT
LGOTHER: CALL    ISMEM
""")
    source = source.replace('        CSEG\n', '        ASEG\n').replace(
        '        .PHASE  0103H', '        ORG 0103H').replace('        .DEPHASE', '')
    builder = build.Builder(args.workspace, work, args.assembler)
    code, labels = builder.assemble('stat', 0x103, source,
        includes={'common/duselect.inc': (build.SRC / 'utilities/common/duselect.inc').read_text()},
        BMGATE=gates['GATE'], BMWARM=gates['BIOS']+3, SPLIT=report['split'])
    check(labels['START'] == 0x103 and 'LGOTHER' in labels and 'LGREAD' in labels, 'STAT link drift')
    program = build.jump(0x103) + code
    return builder.data_disk(stat=program), digest(program)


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
        if self.case == 'retry':
            check(exchange(b'S', MENU) == MENU, 'basic profile offered ANSI suppression')
        if self.step:
            keys = (b'v', b'B') if self.step == 'Startup' else (b'v', b'B', b'M')
            for key in keys:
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
        exercise_ccp(exchange, self.limits)

    @staticmethod
    def replace_setting(path, image):
        with path.open('r+b') as stream:
            stream.seek(installer.OFFSET)
            stream.write(image[installer.OFFSET:installer.OFFSET+128])


def exercise_ccp(exchange, limits):
    prompt = reference.console.prompt()
    if limits:
        exchange(b'big\r', b' \r\n62 KiB COM passed\r\n' + prompt)
        exchange(b'b0:xl\r', b' \r\n\r\nFILE WILL NOT FIT\r\n' + prompt)
        exchange(b'big\r', b' \r\n62 KiB COM passed\r\n' + prompt)
    else:
        reply = exchange(b'info\r', prompt)
        check(reply.count(installation.INFO) == 1 and b'B0:INFO' not in reply
              and TITLE not in reply, 'startup repeated')
    exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


class Minimal:
    def __init__(self, *, damaged=False, limits=False):
        self.damaged = damaged
        self.limits = limits

    def exercise(self, exchange):
        exchange(b'', HINT)
        if self.damaged:
            failure = TITLE + b'Startup failed\r\n' + STACK + MENU
            check(exchange(b'\r', MENU) == failure, 'bad startup accepted')
        else:
            check(exchange(b'R', MENU) == TITLE + MENU, 'missing minimal option')
        unit = b'3' if self.limits else b'1'
        reply = b'B: unit ' + unit + b'\r\nStartup skipped\r\nChecks passed\r\n' + STACK + b'\r\n'
        prompt = reference.console.prompt()
        check(exchange(b'm', prompt) == reply + installation.BANNER + prompt,
              'unexpected command on minimal boot')
        exercise_ccp(exchange, self.limits)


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
        check_menu_log(exchange, [b'Verify', b'NDR failed'])
        with self.path.open('r+b') as stream:
            stream.seek(RECORD*128)
            stream.write(b'\0')
        exchange(b'R', b'!\r\nSystem halted', b'System halted')


def minimal_trials(args, work, profile, image, template, report, data, pins, traces):
    """Keep the same physical media across minimal and ordinary cold starts."""
    split = report['split']
    for case in ('minimal', 'minimal-stale', 'minimal-damaged', 'minimal-limits'):
        root = work / case
        disks = root / 'disks'
        disks.mkdir(parents=True)
        boot = bytearray(image)
        limits = case == 'minimal-limits'
        bad = case == 'minimal-damaged'
        expected = data
        if limits:
            selected = installer.select(template, report, 3, 'B0:EXIT')
            boot[installer.OFFSET:] = selected[installer.OFFSET:]
            expected = (args.demo / profile / 'driveb.dsk').read_bytes()
        if bad:
            boot[installer.OFFSET+128] ^= 1
        path = disks / 'drivea.dsk'
        path.write_bytes(boot)
        disk = disks / ('drived.dsk' if limits else 'driveb.dsk')
        disk.write_bytes(expected)
        if case == 'minimal-stale':
            # An interrupted batch would run EXIT if it were resumed.
            queue = work / 'queue'
            queue.write_bytes(b'\x07B0:EXIT'.ljust(128, b'\0'))
            subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', str(disk.resolve()),
                            queue.name, '0:$$$.SUB'], cwd=work, check=True)
            expected = disk.read_bytes()
            entry = b'\0$$$     SUB'
            check(expected.count(entry) == 1, 'stale queue not installed')
            expected = expected.replace(entry, b'\xe5' + entry[1:])
        _, traces[case], _, _ = reference.console.run_console(
            root, args, split, case, scenario=Minimal(damaged=bad, limits=limits))
        check(path.read_bytes() == boot and disk.read_bytes() == expected,
              'unexpected minimal writes: ' + case)
        if case == 'minimal':
            _, traces['after-minimal'], _, _ = reference.console.run_console(
                root, args, split, 'after-minimal', scenario=Automatic('enter'))
            check(path.read_bytes() == boot and
                  digest(disk.read_bytes()) == pins['minimal']['after_sha256'] and
                  traces['after-minimal'] == traces['enter'], 'override survived cold start')


class Admission:
    """Change the candidate only while the test dialogue waits at handoff."""
    def __init__(self, path, image, case):
        self.path = path
        self.image = image
        self.case = case

    def replace(self, start, data):
        with self.path.open('r+b') as stream:
            stream.seek(start)
            stream.write(data)
        self.image[start:start+len(data)] = data

    def exercise(self, exchange):
        if self.case.startswith('ccp-'):
            # The original raw checks have already covered the entire
            # padded CCP. Change only the last byte before the second read.
            start = RECORD * 128 - 1
            good = self.image[start:start+1]
            bad = bytes([good[0] ^ 1])
            step = b'CCP'
            rejected = b'CCP install failed\r\n'
        else:
            start = build.NDR_RECORD * 128
            good = self.image[start:start+512]
            bad = self.image[start+512:start+1024]
            check(good != bad, 'missing negative candidate')
            step = b'NDR'
            rejected = b'NDR admission failed\r\n'
        exchange(b'', HINT)
        check(exchange(b'\r', b'~') == b'~', 'handoff pause')
        self.replace(start, bad)
        if self.case.endswith('-reload'):
            self.replace(RECORD*128, b'\0')
            exchange(b' ', rejected + b'!\r\nSystem halted', b'System halted')
            return
        menu = rejected + TITLE + MENU
        check(exchange(b' ', MENU) == menu, 'late rejection: ' + self.case)
        check_menu_log(exchange, [b'Normal boot', b'Checks passed', rejected.rstrip()])
        # The new dialogue must read the disk again, even for minimal boot.
        check(exchange(b'M', MENU) == b'B: unit 1\r\nStartup skipped\r\n' + step + b' failed\r\n'
              + STACK + MENU, 'minimal bypassed a required image')
        self.replace(start, good)
        minimal = b'B: unit 1\r\nStartup skipped\r\nChecks passed\r\n' + STACK + b'~'
        check(exchange(b'M', b'~') == minimal, 'minimal retry blocked')
        if self.case.endswith('-normal'):
            # A failed minimal attempt must not suppress a later normal boot.
            self.replace(start, bad)
            check(exchange(b' ', MENU) == b'\r\n' + menu, 'repeat handoff rejection')
            self.replace(start, good)
            check(exchange(b'B', b'~') == b'B: unit 1\r\nStartup enabled\r\nChecks passed\r\n'
                  + STACK + b'~', 'normal retry blocked')
        prompt = reference.console.prompt()
        startup = b'\r\nB31> B0:INFO\r\n' + installation.INFO if self.case.endswith('-normal') else b''
        check(exchange(b' ', prompt) == b'\r\n' + installation.BANNER + startup + prompt,
              'cold startup after rejection')
        exercise_ccp(exchange, self.case.endswith('-minimal'))


def admission_trials(args, work, source, image, report, data, pins, traces):
    folder = work / 'handoff'
    folder.mkdir()
    paused, _, _, stats = prepare(args, folder, source, pause=True)
    start = RECORD * 128
    end = start + stats['records'] * 128
    check(paused[128:start] == image[128:start] and paused[end:] == image[end:],
          'test pause changed the core, providers or configuration')
    for case in ('late-normal', 'late-minimal', 'late-reload',
                 'ccp-normal', 'ccp-minimal', 'ccp-reload'):
        root = folder / case
        disks = root / 'disks'
        disks.mkdir(parents=True)
        boot = disks / 'drivea.dsk'
        boot.write_bytes(paused)
        disk = disks / 'driveb.dsk'
        if case.endswith('-normal'):
            disk.write_bytes(data)
        elif case.endswith('-minimal'):
            demo = (args.demo / source.parent.name / source.name / 'driveb.dsk').read_bytes()
            disk.write_bytes(demo)
        expected = bytearray(paused)
        _, traces[case], _, _ = reference.console.run_console(
            root, args, report['split'], case, scenario=Admission(boot, expected, case))
        check(boot.read_bytes() == expected, 'admission retry wrote raw media')
        if not case.endswith('-reload'):
            check(expected == paused, 'required image not restored')
            target = digest(demo) if case.endswith('-minimal') else pins['minimal']['after_sha256']
            check(digest(disk.read_bytes()) == target, 'unexpected writes after retry')
    return stats['image']


class SetupBuilder(build.Builder):
    """Vary inputs to real cold checks only in a disposable guest."""
    def component(self, name, start, limit, *args, **kwargs):
        if name == 'launch':
            source = (build.BANK / 'launch.mac').read_text()
            check(source.count('        LD DE,CCPDISK\n') == 1 and
                  source.count('        LD E,1\n') == 1, 'CCP installation inputs moved')
            source = source.replace('        LD DE,CCPDISK\n', """        LD A,'~'
        OUT (1),A
WAITSET: IN A,(0)
        RRCA
        JR NC,WAITSET
        IN A,(1)
        LD (CHOICE),A
        LD DE,CCPDISK
        CP '1'
        JR NZ,TRACKOK
        LD D,77                    ; one track beyond the raw boot disk
TRACKOK:
""").replace('        LD E,1\n', """        LD E,1
        LD A,(CHOICE)
        CP '2'
        JR NZ,DRIVEOK
        INC E                      ; C is unavailable on this profile
DRIVEOK:
""").replace('        END\n', 'CHOICE: DB 0\n        END\n')
            labels = super().component(name, start, limit, *args, source=source, **kwargs)
            self.choice = labels['CHOICE']
            return labels
        if name == 'console':
            source = (build.BANK / 'console.mac').read_text()
            default = '        LD HL,192\n'
            check(source.count(default) == 1, 'CCP history default moved')
            kwargs['CHOICE'] = self.choice
            kwargs['source'] = source.replace(default, """        LD A,(CHOICE)
        LD HL,192
        CP '3'
        JR NZ,CHECKSIZE
        DEC HL                     ; 191 is not an allowed history size
CHECKSIZE:
        CP '4'
        JR NZ,SETPDS
        LD HL,128                  ; valid size but wrong Banked boundary
SETPDS:
""")
        return super().component(name, start, limit, *args, **kwargs)


class Setup:
    def exercise(self, exchange):
        exchange(b'', HINT)
        check(exchange(b'\r', b'~') == b'~', 'missed CCP setup')
        rejected = b'CCP install failed\r\n' + TITLE + MENU
        retry = b'\r\nChecks passed\r\n' + STACK + b'\r\n~'
        for key, cause in ((b'1', 'raw track'), (b'2', 'drive'), (b'3', 'history size'),
                           (b'4', 'private boundary')):
            check(exchange(key, MENU) == rejected, 'missed CCP failure: ' + cause)
            if key != b'4':
                check(exchange(b'M', b'~') == b'B: unit 1\r\nStartup skipped' + retry, 'minimal setup')
        check(exchange(b'B', b'~') == b'B: unit 1\r\nStartup enabled' + retry, 'normal setup')
        prompt = reference.console.prompt()
        check(exchange(b'0', prompt) == installation.BANNER + b'\r\nB31> B0:INFO\r\n'
              + installation.INFO + prompt, 'startup after CCP setup failure')
        exercise_ccp(exchange, False)


def setup_trial(args, work, source, data, pins, traces):
    root = work / 'ccp-setup'
    disks = root / 'disks'
    disks.mkdir(parents=True)
    image, _, report, stats = prepare(args, root, source, builder_class=SetupBuilder)
    boot = disks / 'drivea.dsk'
    boot.write_bytes(image)
    disk = disks / 'driveb.dsk'
    disk.write_bytes(data)
    _, traces['ccp-setup'], _, _ = reference.console.run_console(
        root, args, report['split'], 'ccp-setup', scenario=Setup())
    check(boot.read_bytes() == image and digest(disk.read_bytes()) == pins['minimal']['after_sha256'],
          'unexpected CCP setup writes')
    return stats['image']


class WarmBuilder(build.Builder):
    """Pause only in the disposable fixture, after dispatch has closed."""
    def component(self, name, start, limit, *args, **kwargs):
        if name == 'system':
            # 0 leaves both slots alone, 1 damages PRIMARY, 2 also
            # damages the loader copy, 3 damages SECOND alone.
            includes = kwargs['includes']
            origin = 0x1360
            probe = f"""        LD A,'~'
        OUT (1),A
WAITRET: IN A,(0)
        RRCA
        JR NC,WAITRET
        IN A,(1)
        CP '0'
        JR Z,CONTINUE
        CP '2'
        JR NZ,DIRFAULT
        LD HL,{build.LOADER_COPY}
        INC (HL)
DIRFAULT: LD HL,PRIMARY
        CP '3'
        JR NZ,FLIP
        LD HL,SECOND
FLIP:   INC (HL)
CONTINUE: RET"""
            self.component('warm-probe', origin, 0x1400, build.absolute(probe, origin),
                           **build.select(kwargs, 'PRIMARY SECOND'))
            includes['warm-validate.inc'] = f'        CALL {origin}\n' + includes['warm-validate.inc']
        return super().component(name, start, limit, *args, **kwargs)


class WarmReturn:
    def __init__(self, case, path):
        self.case = case
        self.path = path

    def exercise(self, exchange):
        prompt = reference.console.prompt()
        exchange(b'', HINT)
        check(exchange(b'\r', prompt) == installation.BANNER + prompt, 'warm fixture startup')

        def launch():
            reply = exchange(b'info\r', b'~')
            check(reply.count(installation.INFO) == 1, 'missing application return')

        launch()
        if self.case in ('warm-second', 'warm-retained'):
            check(exchange(b'0', prompt) == prompt, 'healthy warm return')
            launch()
        if self.case == 'warm-shadow':
            stop = b'!]\r\nSystem halted'
            check(exchange(b'2', stop, b'System halted') == stop, 'bad loader copy accepted')
            return
        rejected = b'NDR binding lost\r\n'
        if self.case == 'warm-reload':
            with self.path.open('r+b') as stream:
                stream.seek(RECORD*128)
                stream.write(b'\0')
            stop = rejected + b'!\r\nSystem halted'
            check(exchange(b'1', stop, b'System halted') == stop, 'bad dialogue accepted')
            return
        fault = b'3' if self.case == 'warm-second' else b'1'
        check(exchange(fault, MENU) == rejected + TITLE + MENU, 'warm rejection')
        check_menu_log(exchange, [b'Normal boot', b'Checks passed', b'Starting CCP', rejected.rstrip()])
        minimal = self.case == 'warm-second'
        status = b'skipped' if minimal else b'disabled'
        passed = b'B: unit 1\r\nStartup ' + status + b'\r\nChecks passed\r\n' + STACK
        check(exchange(b'M' if minimal else b'B', prompt) ==
              passed + b'\r\n' + installation.BANNER + prompt, 'warm retry blocked')
        launch()
        check(exchange(b'0', prompt) == prompt, 'bad return after recovery')
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


def warm_trials(args, work, source, data, traces):
    folder = work / 'warm'
    folder.mkdir()
    image, template, report, _ = prepare(args, folder, source, builder_class=WarmBuilder)
    selected = installer.select(template, report, 1, '')
    raw = image[:installer.OFFSET] + selected[installer.OFFSET:]
    for case in ('warm-primary', 'warm-second', 'warm-retained', 'warm-shadow', 'warm-reload'):
        root = folder / case
        disks = root / 'disks'
        disks.mkdir(parents=True)
        boot = disks / 'drivea.dsk'
        boot.write_bytes(raw)
        disk = disks / 'driveb.dsk'
        disk.write_bytes(data)
        _, traces[case], _, _ = reference.console.run_console(
            root, args, report['split'], case, scenario=WarmReturn(case, boot))
        expected = bytearray(raw)
        if case == 'warm-reload':
            expected[RECORD*128] = 0
        check(boot.read_bytes() == expected and disk.read_bytes() == data, 'warm disk drift')
    return digest(raw)


class UnreadableMonitor(build.Builder):
    """Ask the guest reader for the first track beyond the boot disk."""
    def component(self, name, start, limit, *args, **kwargs):
        if name == 'monitor-init':
            kwargs['MONDISK'] = build.position(installer.SIZE // 128)
        return super().component(name, start, limit, *args, **kwargs)


class ProbeMonitor(build.Builder):
    """Print a raw marker on entry to the test initializer."""
    prefix = "        LD A,'~'\n        OUT (1),A\n"

    def assemble(self, name, origin, source=None, *args, **kwargs):
        if name == 'ansi':
            check(source.count('D_ACTIVATE:\n') == 1, 'ANSI initializer moved')
            source = source.replace('D_ACTIVATE:\n', 'D_ACTIVATE:\n' + self.prefix)
        return super().assemble(name, origin, source, *args, **kwargs)


class RejectingMonitor(ProbeMonitor):
    """A correctly checksummed test image that declines activation."""
    prefix = '        LD A,1\n        RET\n'


class BasicConsole:
    def __init__(self, reason, minimal=False):
        self.reason = reason
        self.minimal = minimal

    def exercise(self, exchange):
        exchange(b'', HINT)
        warning = b'ANSI ' + self.reason + b' failed, using basic console\r\n'
        prompt = reference.console.prompt()
        if self.minimal:
            check(exchange(b'R', ANSI_MENU) == TITLE + ANSI_MENU, 'monitor affected early menu')
            prefix = b'B: unit 1\r\nStartup skipped\r\nChecks passed\r\n' + STACK + b'\r\n'
            key, startup = b'M', b''
        else:
            prefix, key = b'', b'\r'
            startup = b'\r\nB31> B0:INFO\r\n' + installation.INFO
        check(exchange(key, prompt) == prefix + warning + installation.BANNER + startup + prompt,
              'missing monitor fallback')
        exercise_ccp(exchange, self.minimal)


class AnsiConsole:
    def __init__(self, minimal=False, marker=b''):
        self.minimal = minimal
        self.marker = marker

    @staticmethod
    def row(text):
        # The host renderer positions the cursor after each printable byte.
        return b'\x1b[24;1H' + b''.join(bytes([c]) + f'\x1b[24;{col}H'.encode()
                                       for col, c in enumerate(text, 2))

    def exercise(self, exchange):
        exchange(b'', HINT)
        prompt = self.row(b'B31> _ ') + self.row(b'B31> ')
        banner = self.row(installation.BANNER.splitlines()[0])
        if self.minimal:
            check(exchange(b'R', ANSI_MENU) == TITLE + ANSI_MENU, 'monitor ran before recovery')
            first = exchange(b'M', prompt)
            check(first.startswith(b'B: unit 1\r\nStartup skipped\r\nChecks passed\r\n'
                                   + STACK + b'\r\n' + banner), 'ANSI minimal boot')
            reply = exchange(b'partial\r', prompt)
            check(self.row(b'Partial') in reply and b'ignored' not in reply, 'ANSI string escape')
            for command, expected in ((b'big', b'62 KiB COM passed'), (b'b0:xl', b'FILE WILL NOT FIT'),
                                      (b'big', b'62 KiB COM passed')):
                check(self.row(expected) in exchange(command+b'\r', prompt), 'ANSI TPA boundary')
        else:
            first = exchange(b'\r', prompt)
            check(first.startswith(self.marker + banner) and self.row(b'B31> B0:INFO') in first,
                  'ANSI startup or saved command')
            info = self.row(installation.INFO.splitlines()[0])
            check(first.count(info) == 1, 'missing ANSI startup output')
            check(exchange(b'info\r', prompt).count(info) == 1, 'ANSI application return')
        exchange(b'exit\r', b'\r\nSystem halted', b'System halted')


def log_text(events):
    rows = events[-12:] or [b'[Empty]']
    if len(events) > 12:
        rows = [b'[Earlier events dropped]'] + rows
    return b'Startup log\r\n' + b''.join(row+b'\r\n' for row in rows)


def check_menu_log(exchange, events, menu=MENU):
    expected = b'\r\n' + log_text(events) + menu
    check(exchange(b'L', menu) == expected, 'unexpected recovery history')


class SkipMonitor:
    """Exercise the ANSI choice independently of the startup command."""
    def __init__(self, case):
        self.case = case

    def exercise(self, exchange):
        exchange(b'', HINT)
        check(exchange(b'R', ANSI_MENU) == TITLE + ANSI_MENU, 'initializer ran before menu')
        check(exchange(b's', OFF_MENU) == OFF_MENU, 'skip not armed')
        prefix = b'B: unit 1\r\nStartup '
        passed = b'\r\nChecks passed\r\n' + STACK + b'\r\n'
        skipped = b'ANSI skipped, using basic console'
        prompt = reference.console.prompt()
        if self.case == 'mapper':
            for key, status in ((b'B', b'enabled'), (b'M', b'skipped')):
                check(exchange(key, OFF_MENU) == prefix + status + b'\r\nCore failed\r\n' + STACK + OFF_MENU,
                      'suppression bypassed required mapper')
            exchange(b'H', b'\r\nSystem halted', b'System halted')
            return
        if self.case == 'probe':
            check(exchange(b'S', ANSI_MENU) == ANSI_MENU, 'toggle did not restore ANSI')
            check(exchange(b'S', OFF_MENU) == OFF_MENU, 'toggle did not suppress ANSI')
            check(exchange(b'V', OFF_MENU) == prefix + b'enabled' + passed + OFF_MENU[2:],
                  'verification changed selection or ran initializer')
            check_menu_log(exchange, [b'Verify', b'Checks passed'], OFF_MENU)
            expected = (prefix + b'enabled' + passed + skipped + b'\r\n' + installation.BANNER +
                        b'\r\nB31> B0:INFO\r\n' + installation.INFO + prompt)
            check(exchange(b'B', prompt) == expected, 'initializer ran or saved startup changed')
            exercise_ccp(exchange, False)
            return
        if self.case == 'startup':
            check(exchange(b'B', OFF_MENU) == prefix + b'failed\r\n' + STACK + OFF_MENU,
                  'suppression bypassed startup validation')
        expected = prefix + b'skipped' + passed + skipped + b'\r\n' + installation.BANNER + prompt
        check(exchange(b'M', prompt) == expected, 'unexpected monitor or startup activity')
        if self.case == 'startup':
            events = [b'Normal boot', b'Startup failed', b'Minimal boot', b'Checks passed',
                      skipped, b'Starting CCP']
            exchange(b'stat log\r', b'stat log \r\n' + log_text(events) + prompt)
            exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')
        else:
            exercise_ccp(exchange, True)


class LogSession:
    def __init__(self, case, split):
        self.case = case
        self.split = split

    def exercise(self, exchange):
        prompt = reference.console.prompt()
        events = []
        exchange(b'', HINT)
        if self.case == 'log-retry':
            exchange(b'\r', b'Startup failed\r\n' + STACK + MENU)
            events.extend([b'Normal boot', b'Startup failed'])
            check_menu_log(exchange, events)
            check_menu_log(exchange, events)
            exchange(b'R', HINT)
            events.append(b'Restart')
        menu = ANSI_MENU if self.case in ('log-ansi', 'log-fallback', 'log-stale') else MENU
        exchange(b'r', menu)
        if self.case == 'log-ansi':
            exchange(b'S', OFF_MENU)
            exchange(b'R', HINT)
            events.append(b'Restart')
            check(exchange(b'R', ANSI_MENU) == TITLE + ANSI_MENU, 'restart retained suppression')
        check_menu_log(exchange, events, menu)
        if self.case == 'log-full':
            for _ in range(7):
                exchange(b'V', b'Checks passed\r\n' + STACK + MENU)
                events.extend([b'Verify', b'Checks passed'])
            check_menu_log(exchange, events)
        events.extend([b'Minimal boot', b'Checks passed'])
        if self.case == 'log-ansi':
            row = AnsiConsole.row
            mark = row(b'B31> _ ') + row(b'B31> ')
            exchange(b'M', mark)
            events.extend([b'ANSI active', b'Starting CCP'])
            output = exchange(b'stat log\r', mark)
            for text in log_text(events).splitlines():
                pos = output.find(row(text))
                check(pos >= 0, 'ANSI log disagreement')
                output = output[pos+len(row(text)):]
            exchange(b'exit\r', b'\r\nSystem halted', b'System halted')
            return
        first = exchange(b'M', prompt)
        if self.case == 'log-fallback':
            warning = b'ANSI CRC failed, using basic console'
            check(warning in first, 'missing fallback message')
            events.append(warning)
        events.append(b'Starting CCP')
        if self.case == 'log-stale':
            reply = exchange(b'stat log\r', prompt)
            check(b'requires matching BetterCP/M Banked build' in reply and
                  b'Startup log' not in reply, 'stale STAT accepted')
        else:
            expected = b'stat log \r\n' + log_text(events) + prompt
            exchange(b'stat log\r', expected)
            if self.case == 'log-retry':
                check(b'Try STAT LOG or STAT MEM.' in exchange(b'info\r', prompt), 'INFO command list')
                reply = exchange(b'stat mem\r', prompt)
                check(f'MMU split {self.split:04X}h'.encode() in reply and
                      b'TPA 63488 bytes (62 KiB)' in reply, 'STAT MEM drift')
                exchange(b'logtest\r', b'Log snapshot passed\r\n' + prompt)
            exchange(b'stat log\r', expected)
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


def log_trials(args, work, report, image, traces, *, basic=None):
    disk, sha = stat_disk(args, work, report, image)

    def run(name, raw, media):
        disks = work / name / 'disks'
        disks.mkdir(parents=True)
        a, b = disks / 'drivea.dsk', disks / 'driveb.dsk'
        a.write_bytes(raw)
        b.write_bytes(media)
        _, traces[name], _, _ = reference.console.run_console(
            disks.parent, args, report['split'], name, scenario=LogSession(name, report['split']))
        check(a.read_bytes() == raw and b.read_bytes() == media, 'log wrote media: ' + name)

    damaged = bytearray(image)
    if basic is None:
        damaged[installer.OFFSET+128] ^= 1
        builder = build.Builder(args.workspace, work, args.assembler)
        code, _ = builder.assemble('logtest', 0x100)
        (work / 'logtest.com').write_bytes(code)
        probe = work / 'logtest.dsk'
        probe.write_bytes(disk)
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', probe.name, 'logtest.com',
                        '31:LOGTEST.COM'], cwd=work, check=True)
        run('log-retry', damaged, probe.read_bytes())
        run('log-full', image, disk)
    else:
        damaged[report['components']['ansi']['offset']] ^= 1
        run('log-ansi', image, disk)
        run('log-fallback', damaged, disk)
        run('log-stale', damaged, basic)
    return disk, dict(stat_sha256=sha, data_sha256=digest(disk))


def monitor_trials(args, work, source, data, pins, traces, basic):
    root = work / 'monitor'
    root.mkdir()
    image, _, report, stats = prepare(args, root, source, monitor=True)
    part = report['components']['ansi']
    damaged = bytearray(image)
    damaged[part['offset'] + part['capacity'] - 1] ^= 1
    result = dict(image=stats['image'], bytes=part['code_bytes'], records=part['capacity']//128,
                  first_record=part['offset']//128, address=part['address'],
                  dialogue_bytes=stats['dialogue_bytes'], skip_address=report['components']['skip-monitor']['address'],
                  init_bytes=report['components']['monitor-init']['size'])

    def run(case, raw, scenario, disk_data, expected, *, reboot=None):
        disks = root / case / 'disks'
        disks.mkdir(parents=True)
        boot, disk = disks / 'drivea.dsk', disks / 'driveb.dsk'
        boot.write_bytes(raw)
        disk.write_bytes(disk_data)
        _, traces[case], _, _ = reference.console.run_console(
            disks.parent, args, report['split'], case, scenario=scenario)
        check(boot.read_bytes() == raw and digest(disk.read_bytes()) == expected,
              'unexpected monitor writes: ' + case)
        if reboot:
            # A new cpmsim process boots the very same files, without restaging either disk.
            _, traces[case + '-cold'], _, _ = reference.console.run_console(
                disks.parent, args, report['split'], case + '-cold', scenario=reboot)
            check(boot.read_bytes() == raw and digest(disk.read_bytes()) == expected,
                  'cold boot changed selection or submission')

    after = pins['minimal']['after_sha256']
    demo = (args.demo / source.parent.name / source.name / 'driveb.dsk').read_bytes()
    for name, builder in [('read', UnreadableMonitor), ('init', RejectingMonitor)]:
        folder = root / name
        folder.mkdir()
        trial, _, _, fixture = prepare(args, folder, source, builder_class=builder, monitor=True)
        result[name + '_fixture'] = fixture['image']
        run('ansi-' + name, trial, BasicConsole(name.encode()), data, after)
        if name == 'read':
            run('skip-read', trial, SkipMonitor('read'), demo, digest(demo))
    run('ansi-crc', damaged, BasicConsole(b'CRC'), data, after)
    run('ansi-minimal', damaged, BasicConsole(b'CRC', minimal=True), demo, digest(demo))

    folder = root / 'activation'
    folder.mkdir()
    trial, _, _, fixture = prepare(args, folder, source, builder_class=ProbeMonitor, monitor=True)
    result['activation_fixture'] = fixture['image']
    run('skip-probe', trial, SkipMonitor('probe'), data, after, reboot=AnsiConsole(marker=b'~'))
    run('ansi-active', image, AnsiConsole(), data, after)

    # Leave an OSC string pending at warm boot. Without a parser reset it
    # swallows the next prompt. This program is absent from exported disks.
    builder = build.Builder(args.workspace, root, args.assembler)
    program, _ = builder.assemble('partial', 0x100, build.absolute("""        LD DE,TEXT
        LD C,9
        CALL 5
        JP 0
TEXT:   DB 'Partial',27,']ignored$'""", 0x100))
    (root / 'partial.com').write_bytes(program)
    target = root / 'with-probe.dsk'
    target.write_bytes(demo)
    subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', target.name, 'partial.com',
                    '31:PARTIAL.COM'], cwd=root, check=True)
    probe = target.read_bytes()
    run('ansi-partial', image, AnsiConsole(minimal=True), probe, digest(probe))
    exported, result['utilities'] = log_trials(args, root, report, image, traces, basic=basic)
    for name in ('mapper', 'startup'):
        bad = bytearray(image)
        bad[report['components'][name]['offset']] ^= 1
        run('skip-' + name, bad, SkipMonitor(name), exported, digest(exported))
    if args.export:
        dest = root / 'export'
        dest.mkdir()
        (dest / 'drivea.dsk').write_bytes(image)
        (dest / 'driveb.dsk').write_bytes(exported)
    return result


def qualify(args, work, key, label, pins):
    source = args.images / key / label
    work.mkdir(parents=True)
    image, template, report, stats = prepare(args, work, source)
    check(key == f"abi{report['abi']}" and label == f"{report['split']:04X}", 'wrong profile')
    data = (source / 'driveb.dsk').read_bytes()
    check(digest(data) == report['data_sha256'] == pins['data_sha256'], 'data disk drift')
    traces = {}

    def run(name, boot, step=None, restored=None, limits=False):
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
        elif not step or restored is not None:
            disk = disks / 'driveb.dsk'
            disk.write_bytes(data)
        if name in ('unattended', 'enter', 'restart'):
            scenario = Automatic(name)
        else:
            scenario = Dialogue(name, step, (path, restored) if restored is not None else None, limits)
        _, trace, _, _ = reference.console.run_console(
            root, args, int(label, 16), name, scenario=scenario)
        check(path.read_bytes() == (restored if restored is not None else boot), 'boot media changed')
        if limits:
            check(disk.read_bytes() == demo, 'demo disk changed')
        elif not step or restored is not None:
            check(digest(disk.read_bytes()) == pins['minimal']['after_sha256'], 'unexpected writes')
        traces[name] = trace

    for name in ('enter', 'restart', 'unattended', 'submit'):
        run(name, image)
    for name, raw, step in damaged(image, report['components']):
        run(name, raw, step)
        if name == 'crc':
            run('retry', raw, step, restored=image)
    # Change only the two settings, leaving the recovery code untouched.
    selected = installer.select(template, report, 3, '')
    limits = image[:installer.OFFSET] + selected[installer.OFFSET:]
    run('limits', limits, limits=True)
    invalid = bytearray(limits)
    invalid[installer.OFFSET+126] ^= 1
    run('retry-limits', invalid, 'Installation', restored=limits, limits=True)
    minimal_trials(args, work, Path(key) / label, image, template, report, data, pins, traces)
    stats['handoff_fixture'] = admission_trials(args, work, source, image, report, data, pins, traces)
    stats['setup_fixture'] = setup_trial(args, work, source, data, pins, traces)
    stats['warm_fixture'] = warm_trials(args, work, source, data, traces)
    exported, stats['utilities'] = log_trials(args, work, report, image, traces)
    stats['monitor'] = monitor_trials(args, work, source, data, pins, traces, exported)
    stats['warm_bytes'] = report['components']['recovery-warm']['size']
    stats['shadow_bytes'] = report['components']['loader-shadow']['size']
    stats['return_bytes'] = report['components']['recovery-return']['size']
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
        (dest / 'driveb.dsk').write_bytes(exported)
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
                shutil.copytree(Path(folder) / profile / 'monitor' / 'export',
                                args.export / profile / 'ansi' / 'disks')
    sources = {name: digest((build.ROOT / name).read_bytes()) for name in (
        'src/banked/startup-log.mac', 'src/banked/startup-events.inc', 'src/banked/startup-report.inc',
        'src/banked/info.mac', 'src/banked/stat-log.inc', 'src/banked/logtest.mac', 'src/utilities/stat.mac',
        'src/utilities/common/duselect.inc', 'tools/banked_console_mem.py',
        'docs/engineering/evidence/2.0-console/statmem.inc',
        'src/banked/monitor-init.mac', 'src/banked/bios.mac', 'src/bios/bios.mac',
        'src/rsx/compact/ansi.mac', 'src/rsx/compact/ansi-host.inc', 'src/ccp/ccp.mac',
        'src/banked/ccp.mac', 'src/banked/recovery-key.inc', 'src/banked/recovery-boot.mac',
        'src/banked/recovery.mac', 'src/banked/install.mac', 'src/banked/recovery-return.mac',
        'src/banked/launch.mac', 'src/banked/console.mac', 'src/system/pds-worker.mac',
        'src/banked/recovery-warm.mac', 'src/banked/system.mac',
        'src/banked/mmu-init.inc', 'src/banked/mmu-retry.inc',
        'src/banked/reader.inc', 'src/banked/crc.inc', 'src/system/pds-directory.inc',
        'src/system/command-record.inc', 'src/platform/z80pack/biosplat.inc',
        'tools/check_banked_recovery_console.py', 'tools/check_banked_installation.py',
        'tools/build_banked.py', 'tools/install_banked.py')}
    print(json.dumps(dict(sources=sources, profiles=profiles), indent=2))


if __name__ == '__main__':
    main()
