#!/usr/bin/env python3
"""Exercise random record failures, live FCB retries and cold recovery on cpmsim."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import check_banked_console_random as random_io
import check_banked_ed_recovery as recovery
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_files import equates, RECORD

ed, console, named = random_io.ed, random_io.console, random_io.named
DATA = ROOT/'docs/engineering/evidence/2.0-random-recovery'
SENTINEL = 0xcc


def client(work, args, name, steps, reverse):
    params = equates(BLOCK=0xbfee if reverse else 0x7fee, BUFFER=0x7fc0 if reverse else 0xbfc0)
    commands = ''.join(f'        LD C,{fn}\n        LD HL,{pos}\n        LD A,{byte}\n        CALL STEP\n'
                       for fn, pos, byte in steps)
    src = named.change((DATA/'probe.mac').read_text(), '        INCLUDE steps.inc', commands)
    code, _ = assemble(work, args.assembler, name, params+src, 256)
    check(len(code) <= 2048, 'probe allocation overflow')
    return random_io.xsub.paths.pad(code)


def content(count):
    return b''.join(bytes([i])*RECORD for i in range(count))


def media(work, args, count, kind, probes):
    extras = [(9, b'GROW    DAT', 9, content(count)), (10, b'RELEASE DAT', 41, b'R'*RECORD)]
    for i, (name, steps) in enumerate(probes.items()):
        extras.append((11+i, (name.upper().ljust(8)+'COM').encode(), 43+2*i,
                       client(work, args, name, steps, i == 1)))
    if kind == 'directory':
        # Slots 2 and 4 and all remaining slots after the programs are free.
        slots = [2, 4, *range(11+len(probes), args.fmt.drm+1)]
        taken = {block for _, _, start, data in extras
                 for block in range(start, start+2*((len(data)+2047)//2048), 2)}
        free = (n for n in range(2, 166) if n not in taken and n not in (5, 7)
                and not 65 <= n <= 128)
        for slot in slots:
            extras.append((slot, f'PAD{slot:05d}BIN'.encode(), next(free), bytes([slot])*RECORD))
    image = bytes(console.media(work, args, 0x8000, 'failure', additions=extras))
    files, free = ed.inventory(image, args.fmt)
    if kind == 'disk':
        (work/'pad').write_bytes(b'P'*(free*1024))
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', 'disks/driveb.dsk', 'pad', '0:PAD.BIN'],
                       cwd=work, check=True, timeout=15)
        image = (work/'disks/driveb.dsk').read_bytes()
        files['0:PAD.BIN'] = ((work/'pad').read_bytes(), 0)
        check(ed.inventory(image, args.fmt) == (files, 0), 'disk fixture')
    if kind == 'directory':
        check(len(files)+2 == args.fmt.drm+1 and free > 0, 'directory fixture')
    recovery.filesystem(work, 'disks/driveb.dsk')
    return image


class Session:
    def __init__(self, name, stock=False):
        self.case = name
        self.stock = stock

    def exercise(self, exchange):
        p = console.prompt(0)
        exchange(b'', b'\r\nA0> \rA0> _ \rA0> ' if self.stock else console.prompt())
        exchange(b'B0:\r', b' \r\n'+p)
        raw = exchange(self.case.encode()+b'\r', p)
        lines = raw[:-len(p)].split(b'\r\n')[1:-1]
        check(lines and all(len(row) == 78 for row in lines), f'probe failed {raw[-160:]!r}')
        self.rows = [bytes.fromhex(row.decode()) for row in lines]
        if not self.stock:
            exchange(b'big\r', b' \r\n62 KiB COM passed\r\n'+p)
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


class SafeRetry(random_io.Random):
    def install(self, disk, sizes):
        super().install(disk, sizes)
        # Reassemble the two staged sources before the boot hash is computed.
        # Keep the old profile available as an executable regression control.
        work, asm = self.work, self.args.assembler
        old = console.symbols(work/'random-files.lst')
        ub = console.symbols(work/'random-bdos.lst')
        src = (work/'random-files.mac').read_text()
        marker = '        CALL UB_ENTRY\n        PUSH AF\n        OR A\n        JR NZ,FCBOUT'
        body = (DATA/'retry.inc').read_text()
        src = named.change(src, marker, marker.replace('        PUSH AF', body+'        PUSH AF'))
        src = named.change(src, 'ACTIVE: DW 0', f"""NOEXT:  LD A,4
        JP {ub['UB_RETA']}
ACTIVE: DW 0""")
        code, labels = assemble(work, asm, 'retry-files', src, random_io.BASE)
        check(all(labels[k] == old[k] for k in ('RESETDMA', 'FSBDOS')) and
              labels['FCB']+36 == labels['DMAREC'] == random_io.BASE+len(code)-163, 'adapter drift')
        pos = random_io.BASE-RECORD
        original = (work/'random-files.bin').read_bytes()
        check(disk[pos:pos+sizes['files']] == original, 'unexpected adapter')
        disk[pos:pos+len(original)] = bytes(len(original))
        console.commands.put(disk, random_io.BASE, code, 0x4900)
        sizes['files'] = len(code)

        src = (work/'random-bdos.mac').read_text()
        src = named.change(src, f"        CALL    {old['PUBSPAN']}", f"        CALL    {labels['PUBSPAN']}")
        src = named.change(src, '        CALL    C,UB_EXTENT\n        JP      C,UB_BAD',
                           f"        CALL    C,UB_EXTENT\n        JP      C,{labels['NOEXT']}")
        code, _ = assemble(work, asm, 'retry-bdos', src, 0x6000)
        original = (work/'random-bdos.bin').read_bytes()
        check(len(code) == len(original) == sizes['bdos'], 'BDOS length drift')
        for offset, (a, b) in enumerate(zip(original, code)):
            if a == b:
                continue
            address = 0x6000+offset
            check((ub['UB_PUBLISH'] <= address < ub['UB_MAKE'] or
                   ub['UB_RREAD'] <= address < ub['UB_RWRITE']) and disk[address-RECORD] == a,
                  'unexpected BDOS relink')
            disk[address-RECORD] = b


# A block, a logical extent sharing a directory entry, and a new entry.
CASES = [('missing', 256, 33)] + [
    (kind, n, fn) for fn in (34, 40)
    for kind, n in (('disk', 16), ('disk', 128), ('disk', 256), ('directory', 256))]
VALUE = 0xab
ERROR = {'missing': 4, 'disk': 2, 'directory': 5}


def sequences(n, fn):
    start = [(15, 0, SENTINEL), (33, n-1, SENTINEL)]
    end = [(33, 0, SENTINEL), (16, 0, SENTINEL)]
    attempt = (fn, n, VALUE)
    read = (33, n, SENTINEL)
    # In a new process, first repeat the failure. Then free one block
    # and one slot (unless only reading a hole) without reopening GROW.
    release = [] if fn == 33 else [(19, n, SENTINEL)]
    return dict(fail=start+[attempt, attempt, read]+end,
                retry=start+[attempt]+release+[(34 if fn == 33 else fn, n, VALUE), read]+end,
                cold=start+[read]+end)


def record_offset(fmt, logical):
    track, index = divmod(fmt.reserved_records+logical, fmt.spt)
    return track*fmt.raw_track_bytes+fmt.raw_record_map()[index]*RECORD


def control(work, args, boot, image, kind, stock):
    # Run only on disposable copies. The earlier links can report success
    # for record 256 while silently overwriting record 0 in block 9.
    a, b = (work/'disks'/name for name in ('drivea.dsk', 'driveb.dsk'))
    a.write_bytes(boot)
    b.write_bytes(image)
    session = Session('fail', stock)
    console.run_console(work, args, 0 if stock else 0x8000, 'fail', scenario=session)
    rows = session.rows
    missing = kind == 'missing'
    status = [1, 0, 255 if missing else ERROR[kind], 0, 0, 255, 255]
    check([r[1] for r in rows] == status and rows[2][15] == 2 and
          rows[2][18:35] == rows[1][18:35] and rows[4][2] == (0 if missing else VALUE),
          'review previous extent failure '+kind)
    expected = bytearray(image)
    if not missing:
        pos = record_offset(args.fmt, 9*16)
        check(expected[pos:pos+RECORD] == bytes(RECORD), 'record zero fixture')
        expected[pos:pos+RECORD] = bytes([VALUE])*RECORD
    check(a.read_bytes() == boot and b.read_bytes() == expected, 'control disk drift')
    return dict(status=status, rows_sha256=digest(b''.join(rows)), after_sha256=digest(expected))


def verify_rows(rows, steps, stage, kind, n):
    check(len(rows) == len(steps), 'incomplete diagnostic '+stage)
    for row, (fn, pos, _) in zip(rows, steps):
        check(len(row) == 39 and row[0] == fn and row[3:15] == b'\x02GROW    DAT' and
              row[-3:] == pos.to_bytes(3, 'little'), 'request or FCB drift')
    check(rows[0][1:3] == bytes([1, SENTINEL]) and rows[1][1:3] == bytes([0, n-1]) and
          rows[1][15] == (n-1)//128 and rows[1][-4] == (n-1)%128, 'original last record')
    check(rows[-2][1:3] == bytes(2) and rows[-1][1:3] == bytes([1, SENTINEL]),
          'original record zero or close')
    if stage != 'cold':
        # STEP changes only R0:R1 and the DMA before each call.
        unchanged = rows[1][3:-3]+n.to_bytes(3, 'little')
        errors = rows[2:4] if stage == 'fail' else rows[2:3]
        for row in errors:
            check(row[1:3] == bytes([ERROR[kind], VALUE]) and row[3:] == unchanged,
                  'failed request changed position, map or DMA')
        if stage == 'fail':
            read = rows[4]
            check(read[1:3] == bytes([4 if n == 256 else 1, SENTINEL]), 'hole or EOF')
            if n == 256:
                check(read[3:] == unchanged, 'missing extent changed FCB')
            else:
                check(read[15] == n//128 and read[-4] == n%128, 'EOF position')
            return
        if kind != 'missing':
            check(rows[3][1:3] == bytes([0, SENTINEL]) and rows[3][3:] == unchanged,
                  'delete changed active FCB')
        check(rows[-4][1:3] == bytes([0, VALUE]) and rows[-4][3:] == rows[-3][3:],
              'successful retry position')
    read = rows[-3]
    check(read[1:3] == bytes([0, VALUE]) and read[15] == n//128 and
          read[-4] == n%128 and read[18] == n%128+1, 'new record or length')


def verify(work, args, watched, split, boot, image, limits, gate, case, probes):
    kind, n, fn = case
    files, free = ed.inventory(image, args.fmt)
    check(files['0:GROW.DAT'] == (content(n), 0), 'source fixture')
    results = {}
    for stage, steps in probes.items():
        session = Session(stage)
        after, proof = recovery.boot_once(work, args, watched, split, session, boot, image, limits, gate)
        recovery.filesystem(work, 'disks/driveb.dsk')
        verify_rows(session.rows, steps, stage, kind, n)
        if stage == 'retry':
            if kind != 'missing':
                del files['0:RELEASE.DAT']
                free += 2
            files['0:GROW.DAT'] = (content(n)+bytes([VALUE])*RECORD, 0)
            free -= 2
            # Check even the fifteen records beyond EOF in the newly
            # allocated block. Function 34 leaves those bytes untouched.
            block = session.rows[-3][19+(n//16)%16]
            check(0 < block <= args.fmt.dsm, 'new allocation')
            pos = record_offset(args.fmt, block*16)
            check(after[pos:pos+RECORD] == bytes([VALUE])*RECORD, 'allocation map or payload')
            if kind == 'disk':
                check(block == 41, 'expected reuse of sole free block')
            for i in range(1, 16):
                pos = record_offset(args.fmt, block*16+i)
                expected = bytes(RECORD) if fn == 40 else image[pos:pos+RECORD]
                check(after[pos:pos+RECORD] == expected, 'unexpected block fill')
        else:
            check(after == image, stage+' changed B')
        check(ed.inventory(after, args.fmt) == (files, free), 'allocation or content drift '+stage)
        proof['rows_sha256'] = digest(b''.join(session.rows))
        results[stage] = proof
        image = after
    return results


def regress(work, args, watched, split, image, abi, profile, layout, programs, baseline, limits):
    # Repeat the previous comparison, alias, boundary and interactive sessions
    # on the new boot. STAT.COM embeds the new boot identifiers.
    results = {}
    for case in ('normal', 'backward', 'demo'):
        if case == 'demo':
            before = random_io.demo_disk(work, args, profile, layout, programs, split)
            boot = image
        else:
            before = random_io.comparison(work, args, case == 'backward')
            boot = ed.cold.variant(image, 'disabled')
        _, result = random_io.boot_trial(work, args, boot, before, split, case, abi)
        _, replay = random_io.boot_trial(work, watched, boot, before, split, case, abi)
        check(result == replay, 'regression observer drift')
        trace = work/'stack.trace'
        peaks, _ = named.stacks.measure(trace.read_text(), limits, layout.sym['GATE'])
        trace.unlink()
        keys = ['transcript_sha256', 'keys']
        if case != 'demo':
            keys += ['fcb_sha256', 'before_sha256', 'after_sha256', 'written_sha256']
        check(all(result[k] == baseline[case][k] for k in keys), 'regression '+case)
        depths = {k: v['bytes'] for k, v in peaks.items()}
        check(depths == baseline[case]['depths'], 'regression stack drift '+case)
        results[case] = result['transcript_sha256']
        if case == 'demo':
            results['demo_disk_sha256'] = digest(before)
        if case == 'demo' and args.export:
            dest = args.export/f'abi{abi}'/f'{split:04X}'
            dest.mkdir(parents=True)
            (dest/'drivea.dsk').write_bytes(boot)
            (dest/'driveb.dsk').write_bytes(before)
    return results


def qualify(work, args, observer, abi, baseline, programs, controls, stock_hash):
    work.mkdir()
    layout, item, linked = named.setup(work, args)
    linked = ed.cold.link(work, args, linked)
    stock = console.apps.standard(work, args)
    check(digest(stock) == stock_hash, 'Standard drift')
    if abi == 1:
        old = random_io.Random(work, args, layout, abi)
        prior, _, _ = console.build(work, args, layout, item, linked, 0x8000, profile=old)
        prior = ed.cold.variant(prior, 'disabled')
        check(digest(prior) == baseline['cases']['8000']['normal']['boot_sha256'], 'control drift')
    profile = SafeRetry(work, args, layout, abi)
    boots = {s: console.build(work, args, layout, item, linked, s, profile=profile)
             for s in console.mem.SPLITS}
    sizes = boots[0x8000][1]
    check(sizes == boots[0xc000][1], 'split sizes differ')
    console.mem.build(work, args, layout, linked, sizes, {s: b[2] for s, b in boots.items()})
    limits, budget = named.stacks.placement(layout, linked, sizes, names=profile.floor-layout.sym['BOUND'])
    budget['packed_names'] = budget.pop('ndr_guard')
    check(budget == baseline['budget'], 'common memory drift')
    (work/'diskdefs').write_text(console.fs.diskdefs(args.fmt).replace('os 2.2', 'os p2dos'))
    watched = argparse.Namespace(**vars(args))
    watched.simulator = observer
    cases, pins = {}, {}
    for split, (image, _, _) in boots.items():
        key = f'{split:04X}'
        boot = ed.cold.variant(image, 'disabled')
        pins[key] = dict(boot_sha256=digest(image), comparison_sha256=digest(boot))
        for case in CASES:
            kind, n, fn = case
            name = f'{kind}-{n}-{fn}'
            probes = sequences(n, fn)
            before = media(work, args, n, kind, probes)
            if abi == 1 and split == 0x8000 and n == 256:
                standard = control(work, args, stock, before, kind, True)
                check(standard == control(work, args, prior, before, kind, False),
                      'Standard and earlier Banked differ')
                controls[name] = standard
            result = verify(work, args, watched, split, boot, before, limits, layout.sym['GATE'], case, probes)
            check(cases.setdefault(name, result) == result, 'split drift '+name)
        pins[key]['regressions'] = regress(work, args, watched, split, image, abi, profile, layout,
                                           programs, baseline['cases'][key], limits)
    if args.export:
        random_io.export(args.export/f'abi{abi}', args.simulator)
    return dict(budget=budget, adapter_bytes=sizes['files'], boots=pins, cases=cases)


def main():
    args = named.arguments(__doc__)
    previous = random_io.DATA/'results.json'
    baseline = json.loads(previous.read_text())
    xsub = random_io.xsub
    for directory in (console.DATA, named.DATA, xsub.paths.DATA, ed.cold.sets.DATA, ed.cold.DATA,
                      xsub.DATA, DATA.parent/'2.0-console-ed', recovery.DATA, random_io.DATA):
        receipt = json.loads((directory/'results.json').read_text())
        for name, expected in receipt['sources'].items():
            check(digest((ROOT/name).read_bytes()) == expected, 'stale evidence for '+name)
        if directory == console.DATA:
            for tool in ('simulator', 'assembler'):
                check(digest(getattr(args, tool).read_bytes()) == receipt[tool+'_sha256'], 'wrong '+tool)
    controls = {}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        observer, provenance = named.stacks.instrument(work, args.source.resolve())
        programs = xsub.clients(work, args)
        programs['ed'] = ed.editor(work/'standard', args)
        stock_hash = baseline['standard']['normal']['boot_sha256']
        tests = {key: qualify(work/key, args, observer, abi, baseline[key], programs, controls, stock_hash)
                 for abi, key in enumerate(('abi1', 'abi2'), 1)}
    for name, stages in tests['abi1']['cases'].items():
        for stage, proof in stages.items():
            other = tests['abi2']['cases'][name][stage]
            check(all(proof[k] == other[k] for k in proof if k != 'trace_sha256'), 'ABI drift '+name)
    sources = [Path(__file__).resolve(), DATA/'probe.mac', DATA/'retry.inc', previous,
               recovery.DATA/'results.json', console.fs.BDOS]
    print(json.dumps(dict(scope='Banked random record retries and cold recovery on CCS',
                          sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in sources},
                          observer=provenance, previous_controls=controls, **tests), indent=2))


if __name__ == '__main__':
    main()
