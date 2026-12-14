#!/usr/bin/env python3
"""Check mixed immutable and mutable RSX layouts on the host and in bank 2."""
import argparse
import binascii
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

import check_banked_calls as calls
import model_banked_rsx as model
from check_banked_calls import ROOT, assemble, check, digest
from model_banked_rsx import NONE, START, STOP, put, word

DATA = ROOT / 'docs/engineering/evidence/2.0-rsx-integrity'
BASELINE = DATA.parent / '2.0-rsx-lifecycle/results.json'
COMMON = DATA.parent / '2.0-common-review/results.json'
SOURCE = ROOT / 'src/rsx'
FILES = ('ndr.mac', 'stateful.mac', 'compact/ansi.mac', 'compact/ansi-host.inc')
WORKER, PLAN = 0x6100, 0x6300


def provider(work, assembler, name, base):
    if name == 'ANSI':
        src = (SOURCE / 'compact/ansi.mac').read_text()
        src = src.replace('BASE EQU 08000H', f'BASE EQU 0{base:04X}H')
        src = src.replace('        INCLUDE display-renderer.inc',
                          (SOURCE / 'compact/ansi-host.inc').read_text())
        src = 'M2BANK EQU 0\nHOSTTERM EQU 1\n' + src
    else:
        src = (SOURCE / (name.lower() + '.mac')).read_text()
        src = src.replace('08000H', f'0{base:04X}H', 1).replace('        CSEG', '        ASEG')
        src = src.replace('        .PHASE  RSXBASE', '        ORG RSXBASE').replace(
            '        .DEPHASE', '')
    code, symbols = assemble(work, assembler, name, src, base)
    return code, {k: v-base for k, v in symbols.items()}


def fields(name, s):
    # Explicit declarations for the pinned layouts. Keep the live list separate.
    if name == 'STATEFUL':
        return ((s['SR_COUNTER'], 6),)
    if name == 'ANSI':
        return ((s['H_RC'], 2), (s['D_REV'], s['A_WIRE']-s['D_REV']),
                (s['A_WIRE']+2, 30))
    if name == 'NDR':
        return ((s['NR_TABLE'], 320),)
    raise ValueError('unreviewed layout')


def crc(data):
    return binascii.crc_hqx(data, 0xffff)


def validate(m, ranges):
    # model.layouts has already validated the carrier's entries and word sites.
    protected = {m.entry, m.init, m.stop, *(e[3] for e in m.exports)} - {NONE}
    words = {i for p in m.static + m.live for i in (p, p+1)}
    live = {i for p in m.live for i in (p, p+1)}
    check(not protected & live, 'live entry')
    end = 0
    for p, n in ranges:
        check(end <= p < p+n <= len(m.payload), 'range order or extent')
        check(not (words | protected).intersection(range(p, p+n)), 'protected range')
        end = p+n
    return live.union(*(range(p, p+n) for p, n in ranges))


def relocate(m, ram, base, dest):
    check(len(ram) == m.span, 'allocation length')
    out = bytearray(ram)
    for i in m.static + m.live:
        v = word(ram, i)
        if not v and i in m.live:
            continue
        check(base <= v < base+m.span, 'foreign word')
        put(out, i, v-base+dest)
    return bytes(out)


def immutable(m, ram, base, skip):
    normalized = relocate(m, ram, base, 0)
    return bytes(normalized[i] for i in range(len(m.payload)) if i not in skip)


def companion(identity, expected, ranges):
    # Lab-only appendix to the existing private recipe. The directory's recipe
    # length and CRC cover both parts. Leave BRSX 4 reserved fields untouched.
    return bytes.fromhex(identity) + struct.pack('<HH', expected, len(ranges)) + b''.join(
        struct.pack('<HH', *pair) for pair in ranges)


def admit(m, record, checksum, trusted):
    check(crc(record) == checksum, 'recipe checksum')
    check(len(record) >= m.metadata+36, 'short recipe')
    count = word(record, m.metadata+34)
    check(len(record) == m.metadata+36+4*count, 'recipe length')
    ranges = tuple(struct.iter_unpack('<HH', record[m.metadata+36:]))
    validate(m, ranges)
    check(record == trusted, 'unreviewed recipe')
    return word(record, m.metadata+32), ranges


def plan(m, base, expected, ranges):
    check(START <= base <= STOP-m.span and base % 256 == 0, 'placement')
    events = [(i, 0, 0) for i in m.static] + [(i, 0x4000, 0) for i in m.live]
    events.extend((p, 0x8000, n) for p, n in ranges)
    data = bytearray(struct.pack('<HHH', base, m.span, expected))
    for offset, tag, length in sorted(events):
        data.extend(struct.pack('<H', tag | offset))
        if length:
            data.extend(struct.pack('<H', length))
    data.extend(struct.pack('<H', 0xc000 | len(m.payload)))
    check(PLAN+len(data) <= 0x6f00, 'plan overlaps stack')
    return bytes(data)


def probe(work, args, worker, m, s, split, base, ram, table):
    moved = base != START
    params = dict(SPLIT=split, BASE=base, SPAN=m.span, VERIFY=WORKER,
                  WORKLEN=PLAN-WORKER+len(table), MOVED=int(moved),
                  STAT=int(m.name == 'STATEFUL'), NDR=int(m.name == 'NDR'),
                  ANSI=int(m.name == 'ANSI'), SERVICE=base+m.exports[0][3],
                  BUFFER=base+s.get('SR_BUFFER', 0), RUNTIME=base+s.get('SR_RUNTIME', 0),
                  PROTECTED=base+{'STATEFUL': s.get('SR_SENTINEL'), 'ANSI': m.init,
                                  'NDR': s.get('NR_TABLE', 0)-1}[m.name])
    prefix = ''.join(f'{k} EQU {v}\n' for k, v in params.items())
    code, _ = assemble(work, args.assembler, 'probe', prefix + (DATA/'probe.mac').read_text(), 0)
    check(len(code) < 0xd000 and m.span <= 0x1000, 'probe overlap')
    image = bytearray(65536)
    image[:len(code)] = code
    image[0xd000:0xd000+m.span] = ram
    image[0xe000:0xe000+len(worker)] = worker
    image[0xe200:0xe200+len(table)] = table
    file = work/'case.bin'
    file.write_bytes(b'\xff\x00\x00' + image)
    run = subprocess.run([args.simulator, '-z', '-m', '00', '-d', 'disks', '-x', file.name],
                         cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=10)
    output = run.stdout
    match = re.findall(rb'>([^#]*)#([0-9A-F]+)<', output)
    check(run.returncode == 0 and len(match) == 1,
          f'{m.name} at {base:04X} failed: {output[-320:]!r}')
    terminal, data = match[0]
    result = bytes.fromhex(data.decode())
    check(len(result) == m.span, 'short dump')
    if m.name == 'STATEFUL':
        ptr = base+s['SR_BUFFER']
        check(result[s['SR_RUNTIME']:len(m.payload)] == struct.pack(
            '<6H4B', ptr, ptr, 5, 0, 0xffff, 1+moved, 0xa2+moved, 0xb2, 0xc3, 0xd4),
            'STAT state')
    elif m.name == 'ANSI':
        check(terminal == (b'\x1b[31m' if moved else b'\x1b[4;8H'), 'ANSI output')
        check(word(result, s['H_RC']) == 0x0703 and
              result[s['D_ESC']] == (0 if moved else 2), 'ANSI parser or cursor')
    else:
        check(result[s['NR_TABLE']:len(m.payload)] == b'TEST    \x03\x07'+bytes(310),
              'NDR table')
    check(result[len(m.payload):] == ram[len(m.payload):], 'workspace changed')
    return result, dict(split=f'{split:04X}', base=f'{base:04X}', terminal=terminal.decode(),
                        guest_rejections=3+len(m.live), image_sha256=digest(file.read_bytes()),
                        after_sha256=digest(result), status='PASS')


def reject(action, reason):
    try:
        action()
    except ValueError as error:
        check(str(error) == reason, f'unexpected rejection: {error}')
        return
    raise ValueError(f'missing rejection: {reason}')


def bad_records(m, trusted, ranges):
    prefix = trusted[:m.metadata]
    identity = trusted[m.metadata:m.metadata+32].hex()
    expected = word(trusted, m.metadata+32)
    p, n = ranges[0]
    cases = {
        'empty': (((p, 0),), 'range order or extent'),
        'past payload': (((len(m.payload)-1, 2),), 'range order or extent'),
        'wrap': (((0xfffe, 4),), 'range order or extent'),
        'overlap': (((p, n), (p+n-1, 1)), 'range order or extent'),
        'unsorted': (((p+1, 1), (p, 1)), 'range order or extent'),
        'half static': (((m.static[0]+1, 1),), 'protected range'),
        'entry': (((m.entry, 1),), 'protected range'),
        'export': (((m.exports[-1][3], 1),), 'protected range'),
        'omission': ((), 'unreviewed recipe'),
        'exclude code': (((0, 1),) + ranges, 'unreviewed recipe'),
    }
    if m.live:
        cases['half live'] = (((m.live[0]+1, 1),), 'protected range')
    if m.init != NONE:
        cases['initializer'] = (((m.init, 1),), 'protected range')
    for bad, reason in cases.values():
        record = prefix + companion(identity, expected, bad)
        reject(lambda: admit(m, record, crc(record), trusted), reason)
    for where in (0, m.metadata, m.metadata+32):
        altered = bytearray(trusted)
        altered[where] ^= 1
        reject(lambda: admit(m, altered, crc(trusted), trusted), 'recipe checksum')
        reject(lambda: admit(m, altered, crc(altered), trusted), 'unreviewed recipe')
    reject(lambda: admit(m, trusted[:-1], crc(trusted[:-1]), trusted), 'recipe length')
    return list(cases) + ['truncated', 'prefix', 'identity', 'CRC', 'resealed prefix',
                          'resealed identity', 'resealed CRC']


def faults(m, original, base, other, skip, expected):
    def valid(ram, address):
        try:
            return crc(immutable(m, ram, address, skip)) == expected
        except ValueError:
            return False

    check(valid(original, base) and not valid(original, other), 'origin check')
    check(not valid(original[:-1], base), 'truncated allocation')
    bits = mutable = 0
    ram = bytearray(original)
    for i in range(len(m.payload)):
        if i in skip:
            if i not in m.live and i-1 not in m.live:
                ram[i] ^= 0xff
                check(valid(ram, base), f'mutable byte {i} covered')
                ram[i] ^= 0xff
                mutable += 1
            continue
        for bit in range(8):
            ram[i] ^= 1 << bit
            check(not valid(ram, base), f'undetected bit at {i}:{bit}')
            ram[i] ^= 1 << bit
            bits += 1
    for p in m.live:
        for target in (0, base, base+m.span-1, base-1, base+m.span, 0xffff):
            put(ram, p, target)
            check(valid(ram, base) == (target in (0, base, base+m.span-1)), 'live bounds')
        put(ram, p, word(original, p))
    check(ram == original, 'fault cleanup')
    return dict(base=f'{base:04X}', rejected_bits=bits, accepted_state_bytes=mutable,
                rejected_wrong_base=True, rejected_truncation=True, live_bounds_cases=6*len(m.live))


def study(work, args, worker, m, reference):
    carrier = (args.workspace / 'build/rsx' / (m.name + '.RSX')).read_bytes()
    check(digest(carrier) == reference['input_sha256'], 'unreviewed carrier')
    link = word(carrier, 10)
    original = carrier[512:512+len(m.payload)].ljust(m.span, b'\0')
    code, labels = provider(work, args.assembler, m.name, link)
    check(code == original[:len(m.payload)], 'carrier and source disagree')
    ranges = fields(m.name, labels)
    skip = validate(m, ranges)
    canonical = immutable(m, original, link, skip)
    extra = companion(reference['input_sha256'], crc(canonical), ranges)
    # The old prefix describes the host model only, never a loadable image.
    prefix = m.pack()[:m.metadata]
    trusted = prefix + extra
    record = prefix + companion(digest(carrier), crc(canonical), ranges)
    expected, ranges = admit(m, record, crc(record), trusted)
    bad = bad_records(m, trusted, ranges)
    # A different initial value in a writable field leaves the running CRC
    # unchanged. A preserving reload must still refuse the changed image.
    changed = bytearray(carrier)
    changed[512+ranges[0][0]] ^= 1
    changed_ram = bytes(changed[512:512+len(m.payload)]).ljust(m.span, b'\0')
    check(immutable(m, changed_ram, link, skip) == canonical, 'excluded initializer')
    candidate = prefix + companion(digest(changed), expected, ranges)
    reject(lambda: admit(m, candidate, crc(candidate), trusted), 'unreviewed recipe')
    bad.append('changed mutable initializer')
    low, high = START, STOP-m.span
    pristine, trials = {}, []
    for base, other in ((low, high), (high, low)):
        raw, s = provider(work, args.assembler, m.name, base)
        ram = relocate(m, original, link, base)
        check(len(raw) == len(m.payload) and raw == ram[:len(raw)] and
              fields(m.name, s) == ranges, 'independent relocation check')
        pristine[base] = ram
        trials.append(faults(m, ram, base, other, skip, expected))

    runs = []
    for split in (0xc000, 0x8000):
        ram = pristine[low]
        for base in (low, high):
            check(immutable(m, ram, base, skip) == canonical, 'damaged input')
            table = plan(m, base, expected, ranges)
            result, run = probe(work, args, worker, m, labels, split, base, ram, table)
            check(immutable(m, result, base, skip) == canonical, 'damaged output')
            runs.append(run)
            if base == low:
                # Keep the source intact. Only the copied candidate is rebased.
                ram = relocate(m, result, low, high)
                check(relocate(m, ram, high, low) == result, 'lossy move')
    return dict(input_sha256=digest(carrier), payload=len(m.payload), span=m.span,
                static_words=len(m.static), live_offsets=m.live, writable_ranges=ranges,
                immutable_bytes=len(canonical), canonical_crc16=f'{expected:04X}',
                canonical_sha256=digest(canonical), recipe_bytes=m.metadata,
                appendix_bytes=len(extra), plan_bytes=len(table), rejected_recipes=bad,
                host=trials, runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path, help='checked cpmsim-fullram/z80pack root')
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--simulator', type=Path, required=True)
    args = parser.parse_args()
    if not args.assembler:
        parser.error('specify --assembler or put z80asm on PATH')
    args.assembler = args.assembler.resolve()
    args.simulator = args.simulator.resolve()
    simulator = digest(args.simulator.read_bytes())
    check(simulator == json.loads(COMMON.read_text())['simulator_sha256'], 'wrong cpmsim')
    baseline = json.loads(BASELINE.read_text())
    modules, measurements = model.layouts(args.workspace)
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work/'disks').mkdir()
        worker, symbols = assemble(work, args.assembler, 'verify',
                                   (DATA/'verify.mac').read_text(), WORKER)
        check(symbols['VERIFY'] == WORKER and WORKER+len(worker) <= PLAN, 'worker placement')
        results = {}
        for name in ('NDR', 'STATEFUL', 'ANSI'):
            check(measurements[name] == baseline['modules'][name], 'layout drift')
            results[name] = study(work, args, worker, modules[name], baseline['modules'][name])
    inputs = [Path(__file__).resolve(), Path(model.__file__), Path(calls.__file__),
              BASELINE, COMMON, DATA/'verify.mac', DATA/'probe.mac', *(SOURCE/f for f in FILES)]
    print(json.dumps(dict(scope='Isolated bank 2 CRC worker, host admission and relocation',
                          assembler_sha256=digest(args.assembler.read_bytes()),
                          simulator_sha256=simulator, worker_bytes=len(worker),
                          worker_sha256=digest(worker),
                          sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in inputs},
                          modules=results), indent=2))


if __name__ == '__main__':
    main()
