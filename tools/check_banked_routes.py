#!/usr/bin/env python3
"""Stage 5B host provider preflight and isolated cpmsim sparse-drive reads."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

import build_banked as build
import check_banked_calls as calls
import check_banked_reference as reference
import model_banked_rsx as model
from check_banked_calls import check, digest

SLOTS = 0x1200
SELECTORS = 0x1100
FDF_BASE = 0x2000
FDF_RECORD = 100
LETTERS = 'ABCDEFGHIJKLMNOP'
PLAN = 0x1000
PLAN_RECORD = 15
PLAN_LENGTH = 7 * 128
MAP_RECORD = PLAN_RECORD + PLAN_LENGTH // 128
MAP_LENGTH = 8 * 128
FDF_LENGTH = 6 * 128
LINKS = dict(LY_BIOS=0x600, LY_DISK=0x800, LY_TAB=SLOTS, LY_BUF=0xc00,
             LY_TPA=0xf900, LY_CFG=0xc00)


def needs_fdf(fmt, unit):
    binding = fmt.binding(unit)
    return bool(binding[19] & 15 or binding[52])


def plan(drives, system, required, defaults=()):
    """Check analysis descriptors before emitting any guest selectors."""
    units = build.resolve_units(build.DRIVERS, [(letter, 'mapper', unit)
                                               for letter, unit, _ in drives])
    check(system in units, 'unbound system drive')
    names = [name for name, _ in (*required, *defaults)]
    check(len(names) == len(set(names)), 'duplicate provider')
    manager = model.Manager(name for name, _ in required)
    report = manager.boot(required, defaults)
    _, order = model.registry(manager.active)
    fdf = manager.active.get('FDF')
    available = fdf is not None and (183, model.LEAF) in fdf.module.hooks
    active, withheld = {}, []
    selectors = bytearray([0xff] * 16)
    for letter, unit, key in drives:
        fmt = build.fdf_format.select_fdf(build.ROOT / 'metadata/DISK.FDF', key)
        if needs_fdf(fmt, unit):
            if letter == system:
                check(available and 'FDF' in manager.required, 'required FDF missing')
            if not available:
                withheld.append(letter)
                continue
        selectors[LETTERS.index(letter)] = unit
        active[letter] = (unit, fmt)
    return selectors, active, dict(order=order, withheld=withheld,
                                   fallback=report.get('defaults_rejected'))


def stage_media(work, drives, image):
    disks = work / 'disks'
    disks.mkdir(parents=True)
    # Seed the requested physical media independently of the plan. Even a
    # withheld disk remains physically present, with a readable marker.
    before = {}
    for letter, unit, key in drives:
        fmt = build.fdf_format.select_fdf(build.ROOT / 'metadata/DISK.FDF', key)
        data = bytearray(b'\xe5' * fmt.image_bytes)
        offset = 2 * fmt.raw_track_bytes + fmt.raw_record_map()[5] * 128
        data[offset:offset+128] = letter.encode() * 128
        before[f'drive{"abcd"[unit]}.dsk'] = data

    before['drivea.dsk'] = image
    for name, data in before.items():
        (disks / name).write_bytes(data)
    return before


def boot_trial(args, work, drives, image, trace):
    before = stage_media(work, drives, image)
    result = subprocess.run([args.simulator, '-z', '-m', '00', '-d', 'disks'], cwd=work,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=10, check=True)
    check(trace.encode() + b'\r\nSystem halted' in result.stdout, repr(result.stdout[-300:]))
    for name, data in before.items():
        check((work / 'disks' / name).read_bytes() == data, 'changed disk ' + name)


def trial(args, work, split, drives, system, required, defaults, expected, damage=False):
    selectors, active, info = plan(drives, system, required, defaults)
    work.mkdir(parents=True)
    builder = build.Builder(args.workspace, work, args.assembler)
    builder.place('selectors', SELECTORS, SLOTS, selectors)
    # Both invalid indices would select a real disk without the guest bound.
    guard = active[system][0]
    for index in (16, 255):
        builder.place(f'guard{index}', SELECTORS + index, SLOTS, bytes([guard]))
    for letter, (unit, fmt) in active.items():
        slot = SLOTS + unit * 80
        header = bytearray(16)
        header[10:12] = (slot + 17).to_bytes(2, 'little')
        builder.place(letter, slot, slot + 80, header + fmt.binding(unit))
    fdf = b''
    if 'FDF' in info['order']:
        check(dict([*required, *defaults])['FDF'] ==
              model.layouts(args.workspace)[0]['FDF'].pack(), 'unexpected FDF descriptor')
        code = calls.provider(work, args.assembler, 'fdf', 'FD_DISPATCH', FDF_BASE + 8, SLOTS)
        fdf = code + bytes(-len(code) % 128)
        check(FDF_BASE + len(fdf) < 0x6000, 'FDF overlaps stack reservation')
        builder.store('fdf', FDF_RECORD * 128, fdf, len(fdf))
        if damage:
            builder.disk[FDF_RECORD * 128] ^= 1

    length = FDF_BASE - 0x100
    _, reader = builder.assemble('first', 0, CORELEN=length, CORECRC=0)
    bios = builder.component('routes', 0x100, 0x600, INSTALLED=0, SPLIT=split, SELECTORS=SELECTORS,
                             FDFBASE=FDF_BASE, FDFCOUNT=len(fdf)//128, FDFCRC=build.crc(fdf),
                             FDFPOS=build.position(FDF_RECORD), **build.select(reader, 'READ CRC16'),
                             includes={'recordio.inc': (build.PLATFORM / 'recordio.inc').read_text()},
                             **LINKS)
    builder.mapper(LINKS, bios)
    first, _ = builder.assemble('first', 0, CORELEN=length,
                                CORECRC=build.crc(builder.disk[128:128+length]))
    builder.store('first', 0, first, 128)
    trace = '[!]' if damage else '[' + expected + '--]'
    boot_trial(args, work, drives, builder.disk, trace)
    return dict(info, trace=trace, selectors=selectors.hex(), boot=digest(builder.disk),
                provider_records=len(fdf)//128)


def route_core(args, work, split, *, retry=False):
    """Seal the core without either executable driver or any drive assignment."""
    work.mkdir(parents=True)
    builder = build.Builder(args.workspace, work, args.assembler)
    length = LINKS['LY_DISK'] - 0x100
    check(128 + length == PLAN_RECORD*128, 'plan overlaps core')
    _, reader = builder.assemble('first', 0, CORELEN=length, CORECRC=0)
    includes = {'recordio.inc': (build.PLATFORM / 'recordio.inc').read_text()}
    if retry:
        includes['input.inc'] = build.section((build.PLATFORM / 'biosplat.inc').read_text(),
                                              'PL_CONST:', 'PL_CONOT:')
        includes['say.inc'] = build.section((build.BANK / 'recovery.mac').read_text(),
                                            'SAY:', '; Count touched stack')
    bios = builder.component('routes', 0x100, 0x600, INSTALLED=2 if retry else 1,
                             SPLIT=split, SELECTORS=SELECTORS,
                             PLAN=PLAN, PLANPOS=build.position(PLAN_RECORD), PLANLEN=PLAN_LENGTH,
                             MAPPOS=build.position(MAP_RECORD), MAPLEN=MAP_LENGTH,
                             FDFBASE=FDF_BASE, FDFPOS=build.position(FDF_RECORD), FDFCOUNT=FDF_LENGTH//128,
                             includes=includes,
                             **build.select(reader, 'READ CRC16'), **LINKS)
    first, _ = builder.assemble('first', 0, CORELEN=length,
                                CORECRC=build.crc(builder.disk[128:128+length]))
    builder.store('first', 0, first, 128)
    symbols = build.select(bios, 'BIO_DRIVE BIO_TRACK BIO_SECTOR BIO_DMA BIO_QUART')
    return bytes(builder.disk[:128+length]), symbols, builder.map['routes']['size']


def driver_images(args, work, bios):
    """The mapper uses the probe's BIOS data addresses. FDF needs only the slot base."""
    work.mkdir()
    builder = build.Builder(args.workspace, work, args.assembler)
    builder.mapper(LINKS, bios)
    part = builder.map['mapper']
    mapper = bytes(builder.disk[part['offset']:part['offset']+part['size']])
    fdf = calls.provider(work, args.assembler, 'fdf', 'FD_DISPATCH', FDF_BASE + 8, SLOTS)
    check(len(mapper) <= MAP_LENGTH and len(fdf) <= FDF_LENGTH, 'driver exceeds fixed slot')
    return mapper.ljust(MAP_LENGTH, b'\0'), fdf.ljust(FDF_LENGTH, b'\0')


def install_routes(core, mapper, fdf, selectors, active, system):
    """Stage raw records only. No assembler or core fixups during installation."""
    check(len(core) == PLAN_RECORD*128 and len(mapper) == MAP_LENGTH and
          len(fdf) in (0, FDF_LENGTH) and len(selectors) == 16, 'invalid route image size')
    config = bytearray(PLAN_LENGTH)
    struct.pack_into('<2sBBHH', config, 0, b'R\x01', LETTERS.index(system), int(bool(fdf)),
                     build.crc(mapper), build.crc(fdf))
    offset = SELECTORS - PLAN
    config[offset:offset+16] = selectors
    for index in (16, 255):
        config[offset+index] = active[system][0]
    for unit, fmt in active.values():
        slot = SLOTS + unit*80
        struct.pack_into('<H', config, slot-PLAN+10, slot+17)
        config[slot-PLAN+16:slot-PLAN+80] = fmt.binding(unit)
    struct.pack_into('<H', config, PLAN_LENGTH-2, build.crc(config[:-2]))
    image = bytearray(build.install_banked.SIZE)
    image[:len(core)] = core
    image[len(core):MAP_RECORD*128] = config
    image[MAP_RECORD*128:MAP_RECORD*128+MAP_LENGTH] = mapper
    image[FDF_RECORD*128:FDF_RECORD*128+len(fdf)] = fdf
    return image


def retry_trials(args, root, split, baseline, drives, provider, mapper, fdf, incompatible):
    """Change raw records only while the guest is waiting for an operator."""
    _, bios, size = baseline
    core, symbols, retry_size = route_core(args, root, split, retry=True)
    check(symbols == bios, 'recovery moved private BIOS symbols')
    selectors, active, _ = plan(drives, 'A', provider)
    good = install_routes(core, mapper, fdf, selectors, active, 'A')
    missing = install_routes(core, mapper, b'', selectors, active, 'A')
    declined = install_routes(core, mapper, incompatible, selectors, active, 'A')
    optional = install_routes(core, mapper, b'', selectors, active, 'B')

    def damage(record, length):
        image = good.copy()
        image[record*128+length-1] ^= 1
        return image

    damaged = damage(FDF_RECORD, FDF_LENGTH)
    menu = b'[V]erify [B]oot [H]alt > '
    failed = b'Required FDF failed\r\n'
    passed = b'Checks passed\r\n'
    stop = b']\r\nSystem halted'
    trace = '[*AB-------------P--]'
    boot_trial(args, root / 'automatic', drives, good, trace)
    results = dict(automatic=dict(boot=digest(good), trace=trace))

    def run(name, image, reason, *, halt=False, fallback=False):
        work = root / name
        expected = stage_media(work, [] if halt else drives, image)
        path = work / 'disks/drivea.dsk'

        def change(new):
            check(path.read_bytes() == expected[path.name], 'guest changed boot disk')
            check(new[:len(core)] == core, 'repair changed boot code')
            with path.open('r+b') as stream:
                stream.seek(len(core))
                stream.write(new[len(core):])
            expected[path.name] = new

        class Recovery:
            @staticmethod
            def exercise(exchange):
                def expect(key, reply, final=False):
                    answer = reply + (stop if final else menu)
                    actual = exchange(key, answer, b'System halted' if final else None)
                    check(actual == answer, f'{name}: unexpected output {actual!r}')

                expect(b'', b'[' + reason)
                expect(b'M', b'')  # no bypass for a required dependency
                expect(b'v', reason)
                if halt:
                    expect(b'H', b'', final=True)
                    return
                if fallback:
                    change(optional)
                    expect(b'V', b'~' + passed)
                    expect(b'B', b'~-B-------------P--', final=True)
                    return
                change(good)
                expect(b'V', passed)
                # Verification must neither publish CALL 5 nor authorize a later boot.
                change(damaged)
                expect(b'b', failed)
                change(good)
                expect(b'B', b'*AB-------------P--', final=True)

        keys, trace, _, _ = reference.console.run_console(work, args, split, name, scenario=Recovery())
        for disk, data in expected.items():
            check((work / 'disks' / disk).read_bytes() == data, 'changed disk ' + disk)
        results[name] = dict(initial=digest(image), keys=''.join(keys), transcript=trace,
                             final=digest(expected[path.name]))

    run('plan', damage(PLAN_RECORD, PLAN_LENGTH), b'Invalid installation plan\r\n')
    run('mapper', damage(MAP_RECORD, MAP_LENGTH), b'Mapper failed\r\n')
    run('absent', missing, failed)
    run('damaged', damaged, failed)
    run('incompatible', declined, failed)
    run('change-system', missing, failed, fallback=True)
    run('halt', missing, failed, halt=True)
    return dict(core=digest(core), size=retry_size, added_bytes=retry_size-size, boots=results)


def installed_trials(args, root, mixed, sparse, provider):
    """Exercise the real mapper -> Function 183 edge, including failures after installation."""
    cores = {}
    for split in (0x8000, 0xc000):
        cores[split] = route_core(args, root / f'{split:04X}', split)
    check(cores[0x8000][1] == cores[0xc000][1], 'split changed private BIOS symbols')
    mapper, fdf = driver_images(args, root / 'drivers', cores[0x8000][1])
    result = dict(mapper=digest(mapper), fdf=digest(fdf), cores={}, boots={}, recovery={})
    for split, (core, _, _) in cores.items():
        result['cores'][f'{split:04X}'] = digest(core)

        def run(case, drives, system, expected, *, driver=mapper, service=fdf, fault=None, edit=None):
            # Preflight the intended set, then simulate missing/replaced media
            # independently. The guest must infer the dependency from the binding.
            extended = {letter for letter, unit, key in drives
                        if needs_fdf(build.fdf_format.select_fdf(build.ROOT / 'metadata/DISK.FDF', key), unit)}
            required = provider if system in extended else []
            defaults = provider if extended and not required else []
            selectors, active, _ = plan(drives, system, required, defaults)
            image = install_routes(core, driver, service, selectors, active, system)
            if edit is not None:
                offset, value = edit
                start = PLAN_RECORD*128
                image[start+offset] = value
                end = start+PLAN_LENGTH-2
                struct.pack_into('<H', image, end, build.crc(image[start:end]))
            if fault is not None:
                image[fault] ^= 1
            check(image[:len(core)] == core, 'installation changed sealed boot code')
            key = f'{split:04X}/{case}'
            trace = '[' + expected + ']'
            boot_trial(args, root / key, drives, image, trace)
            result['boots'][key] = dict(trace=trace, boot=digest(image))

        holes = '-B-------------P--'
        full = '*AB-------------P--'
        run('native', sparse, 'B', holes, service=b'')
        run('required', mixed, 'A', full)
        run('default', mixed, 'B', full)
        # Put the FDF drive at the last selector without changing either driver.
        last = [('A', 1, 'MMI008'), ('B', 3, 'MMF017'), ('P', 2, 'MMF009')]
        run('last', last, 'P', 'AB-------------*P--')
        run('last-required', last, 'P', 'F', service=b'')
        run('last-default', last, 'B', '~AB----------------', service=b'')
        shared = [('A', 2, 'MMF009'), ('B', 3, 'MMF017'), ('P', 1, 'MMF009')]
        run('shared', shared, 'B', '*AB-------------*P--')
        run('shared-required', shared, 'P', 'F', service=b'')
        run('shared-default', shared, 'B', '~~-B----------------', service=b'')
        run('bad-plan', mixed, 'A', 'I', fault=PLAN_RECORD*128+2)
        for name, edit in [('system-gap', (2, 2)), ('system-range', (2, 16)),
                           ('raw-unit', (SELECTORS-PLAN, 0)),
                           ('alias', (SELECTORS-PLAN+2, 2)),
                           ('binding', (SLOTS-PLAN+2*80+16, 1)),
                           ('dpb', (SLOTS-PLAN+2*80+10, 0))]:
            run(name, mixed, 'A', 'I', edit=edit)
        run('bad-mapper', mixed, 'B', 'M', fault=MAP_RECORD*128+MAP_LENGTH-1)
        # Valid slot checksums distinguish service compatibility from media damage.
        check(mapper.count(b'BDCF') == 1, 'mapper descriptor drift')
        wrong = bytearray(mapper)
        wrong[mapper.index(b'BDCF')+4] += 1
        run('mapper-version', mixed, 'B', 'M', driver=wrong)
        wrong = bytearray(mapper)
        wrong[mapper.index(b'BDCF')+10] ^= 1
        run('mapper-table', mixed, 'B', 'M', driver=wrong)
        wrong = bytearray(mapper)
        wrong[:4] = b'\x21\xf1\x0b\xc9'  # A descriptor here would straddle the slot boundary.
        run('mapper-overrun', mixed, 'B', 'M', driver=wrong)
        wrong = bytearray(fdf)
        wrong[8:12] = b'\x21\x00\x00\xc9'  # Operation 0 returns HL=0.
        for label, system, expected in [('required', 'A', 'F'), ('default', 'B', '~'+holes)]:
            run(label+'-absent', mixed, system, expected, service=b'')
            run(label+'-damaged', mixed, system, expected, fault=FDF_RECORD*128+FDF_LENGTH-1)
            run(label+'-incompatible', mixed, system, expected, service=wrong)
        result['recovery'][f'{split:04X}'] = retry_trials(
            args, root / f'{split:04X}/retry', split, cores[split], mixed, provider, mapper, fdf, wrong)
    return result


def exercise(args, root):
    modules, _ = model.layouts(args.workspace)
    fdf = modules['FDF']
    test = modules['TEST']
    # Inject a named import into the analysis descriptor only. The executable
    # FDF body has no such import and is exercised separately below.
    consumer = replace(fdf, imports=((b'TEST', 1, 0, 1),))
    sparse = [('P', 1, 'MMI008'), ('B', 3, 'MMF017')]
    mixed = sparse + [('A', 2, 'MMF009')]

    def pack(*items):
        return [(item.name, item.pack()) for item in items]

    def preflight(*items):
        return plan(mixed, 'A', pack(*items))[2]['order']

    check(preflight(consumer, test) == preflight(test, consumer) == ['TEST', 'FDF'],
          'provider order')
    rejected = {}

    def reject(label, reason, attempt):
        try:
            attempt()
        except ValueError as error:
            check(reason in str(error), f'{label}: {error}')
            rejected[label] = str(error)
        else:
            raise ValueError('unexpected admission: ' + label)

    reject('unbound', 'unbound system drive', lambda: plan(sparse, 'A', []))
    reject('missing', 'required FDF missing', lambda: preflight())
    reject('optional', 'required FDF missing', lambda: plan(mixed, 'A', [], pack(fdf)))
    reject('hook', 'required FDF missing', lambda: preflight(replace(fdf, hooks=())))
    reject('duplicate', 'duplicate provider', lambda: preflight(fdf, fdf))
    reject('default import', 'missing dependency',
           lambda: plan(mixed, 'A', pack(consumer), pack(test)))
    for label, version in [('major', (2, 0, 1)), ('minor', (1, 1, 1)), ('caps', (1, 0, 2))]:
        invalid = replace(fdf, imports=((b'TEST', *version),))
        reject(label, 'incompatible', lambda: preflight(invalid, test))
    left = replace(consumer, exports=((b'LEFT', 1, 0, 8, 0),))
    right = replace(test, imports=((b'LEFT', 1, 0, 0),))
    reject('cycle', 'cycle', lambda: preflight(left, right))

    boots = {}
    for split in (0x8000, 0xc000):
        def run(name, drives, system, expected, required=(), defaults=(), damage=False):
            key = f'{split:04X}/{name}'
            boots[key] = trial(args, root / key, split, drives, system, required,
                               defaults, expected, damage)
            return boots[key]

        for i, letter in enumerate(LETTERS):
            run(letter, [(letter, 1 + i % 3, 'MMF017')], letter,
                '-' * i + letter + '-' * (15-i))
        holes = '-B-------------P'
        full = 'AB-------------P'
        run('sparse', sparse, 'P', holes)
        run('system', mixed, 'A', full, pack(fdf))
        run('damaged', mixed, 'A', full, pack(fdf), damage=True)
        run('default', mixed, 'B', full, defaults=pack(fdf))
        fallback = run('fallback', mixed, 'B', holes, defaults=pack(consumer))
        check(fallback['withheld'] == ['A'] and fallback['fallback'] == 'missing dependency',
              'unavailable data provider')
    return dict(rejected=rejected, boots=boots,
                installed=installed_trials(args, root / 'installed', mixed, sparse, pack(fdf)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--simulator', type=Path, required=True)
    args = parser.parse_args()
    if not args.assembler:
        parser.error('z80asm required')
    args.simulator = args.simulator.resolve()
    args.assembler = args.assembler.resolve()
    control = reference.receipt('reference-build')
    check(digest(args.assembler.read_bytes()) == control['assembler_sha256'], 'assembler drift')
    check(digest(args.simulator.read_bytes()) == control['simulator_sha256'], 'simulator drift')
    with tempfile.TemporaryDirectory() as folder:
        results = exercise(args, Path(folder))
    results['sources'] = {path: digest((build.ROOT / path).read_bytes()) for path in (
        'tools/check_banked_console.py', 'src/banked/route-retry.inc',
        'src/banked/recovery.mac', 'src/platform/z80pack/biosplat.inc',
        'tools/build_banked.py', 'tools/check_banked_routes.py', 'tools/model_banked_rsx.py',
        'tools/check_banked_calls.py', 'src/banked/routes.mac', 'src/banked/route-install.inc', 'src/banked/first.mac',
        'src/banked/reader.inc', 'src/banked/crc.inc', 'src/platform/z80pack/disk.mac',
        'src/platform/z80pack/recordio.inc', 'src/rsx/fdf.mac', 'metadata/DISK.FDF')}
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
