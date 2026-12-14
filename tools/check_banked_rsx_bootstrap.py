#!/usr/bin/env python3
"""Boot disposable raw cpmsim disks to exercise Stage 3 module policy."""
import argparse
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

import check_banked_calls as calls
import check_banked_common as common
import check_banked_rsx_integrity as integrity
import check_banked_rsx_recipes as recipes
import fdf_format
import model_banked_rsx as model
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_rsx_integrity import PLAN, WORKER, crc
from check_banked_rsx_recipes import DIRECTORY, SECOND, POOL, STAGE, MANAGER, SHA, RECEIVE

DATA = ROOT/'docs/engineering/evidence/2.0-rsx-bootstrap'
CORELEN = 0x5f00
RECORD = 128
DISKSIZE = 77*26*RECORD
CCS = 'California Computer Systems (40T, DS, DD, 332K)'
BINDING = 0x1100


def build(work, args, file, origin, **params):
    source = (DATA/file).read_text().replace('        INCLUDE crc.inc',
                                             (recipes.DATA/'crc.inc').read_text())
    prefix = ''.join(f'{key} EQU {value}\n' for key, value in params.items())
    return assemble(work, args.assembler, Path(file).stem, prefix+source, origin)


def fdf_item(work, args, m, tables):
    # Audit the checked carrier at its original layout, then assemble the
    # reviewed leaf with the split profile's public operands. No chain calls.
    carrier = (args.workspace/'build/rsx/FDF.RSX').read_bytes()
    ref = json.loads(integrity.BASELINE.read_text())['modules']['FDF']
    check(digest(carrier) == ref['input_sha256'], 'unreviewed FDF')
    source = (integrity.SOURCE/'fdf.mac').read_text().replace(
        '        CSEG', '        ASEG').replace('        .PHASE  RSXBASE',
                                              '        ORG RSXBASE').replace('        .DEPHASE', '')

    def image(base, bdos, tpa, table):
        prefix = f'LY_BDOS EQU {bdos}\nLY_TPA EQU {tpa}\nLY_TAB EQU {table}'
        text = source.replace('        INCLUDE layout.inc', prefix).replace('08000H', str(base), 1)
        return assemble(work, args.assembler, 'mapper', text, base)

    checked, _ = image(0x8000, 0xe2c8, 0xe101, 0xf917)
    check(checked == carrier[512:512+len(m.payload)], 'FDF source drift')
    code, s = image(0x8000, 5, calls.ORIGIN, tables)
    ranges = ((s['FD_INDEX']-0x8000, s['FD_NAME']-s['FD_INDEX']),
              (s['FD_QUART']-0x8000, s['FD_STKTOP']-s['FD_QUART']))
    check(ranges == ((615, 3), (626, 69)) and len(code) == 695, 'FDF workspace')
    raw = integrity.relocate(m, code.ljust(m.span, b'\0'), 0x8000, 0)
    relocated, _ = image(model.START, 5, calls.ORIGIN, tables)
    check(integrity.relocate(m, raw, 0, model.START)[:len(code)] == relocated,
          'FDF fixups disagree with independent assembly')
    skip = integrity.validate(m, ranges)
    expected = crc(integrity.immutable(m, raw, 0, skip))
    table = integrity.plan(m, model.START, expected, ranges)
    packet = bytes(2)+table[2:]+bytes.fromhex(digest(raw))
    tail = m.pack()[64+2*len(m.static):m.metadata]
    record = struct.pack('<H8sH', 12+len(packet)+len(tail), b'FDF     ', len(packet))+packet+tail
    check(len(packet) <= SHA-PLAN and m.hooks == ((183, 0),), 'FDF contract')
    return recipes.Item(m, raw, ranges[0][0], packet, record)


def position(record):
    track, sector = divmod(record, 26)
    check(0 <= track < 77, 'disk capacity')
    return track*256+sector+1


def prepare(work, args, layout, items):
    s = layout.sym
    directory, pool, slots = recipes.catalog(items, False)
    shared = {k: s[k] for k in ('STATE','WINDOW','TRIAL','XTOP','MOVEBYTES','LEAF')}
    manager, _ = recipes.build(work, args, 'manager.mac', MANAGER, PRIMARY=DIRECTORY,
                               SECOND=SECOND, DIRLEN=len(directory), POOL=POOL, SLOTS=POOL,
                               POOLSIZE=len(pool), POOLCRC=crc(pool), NSLOTS=len(items),
                               PLAN=PLAN, STAGE=STAGE, **shared)
    sha, symbols = recipes.build(work, args, 'sha256.mac', SHA)
    worker, _ = assemble(work, args.assembler, 'verify',
                         (integrity.DATA/'verify.mac').read_text(), WORKER)
    receiver, _ = recipes.build(work, args, 'receiver.mac', RECEIVE, PLAN=PLAN,
                                VERIFY=WORKER, SHA256=SHA, HASH=symbols['HASH'])
    services, _ = build(work, args, 'services.mac', s['DOLEAF'], KIND=s['KIND'],
                        RECEIVE=RECEIVE, TABLES=s['TABLES'],
                        MAPENTRY=slots['FDF'][2]+items['FDF'].module.entry,
                        TCAP=slots['ANSI'][2]+dict((e[0], e[3]) for e in items['ANSI'].module.exports)[b'TCAP'],
                        NDR=slots['NDR'][2]+items['NDR'].module.exports[0][3])
    bridge, _ = build(work, args, 'bridge.mac', 0xc000, COLD=s['COLD'])
    # First pass establishes the raw reader address inside the first slot.
    first, boot = build(work, args, 'first.mac', 0, CORELEN=CORELEN, CORECRC=0)
    check(len(first) <= RECORD, 'first sector overflow')
    disk = bytearray(DISKSIZE)
    for base, code, limit in (
            (0x2800, layout.common, 0x3000), (0x3000, bridge, 0x3100),
            (0x3100, services, 0x3200), (0x3200, receiver, 0x3400),
            (0x3400, layout.rsx, 0x3500), (0x3500, worker, 0x3700),
            (0x3900, sha, 0x3e00), (0x4000, layout.os, MANAGER),
            (MANAGER, manager, DIRECTORY), (DIRECTORY, directory, SECOND),
            (POOL, pool, 0x6000)):
        check(base+len(code) <= limit, 'bootstrap overlap')
        disk[base-RECORD:base-RECORD+len(code)] = code
    params = dict(READ=boot['READ'], CRC16=boot['CRC16'], STAGE=STAGE, MANAGE=MANAGER,
                  BINDING=BINDING, POOL=POOL, POOLSIZE=len(pool), DIRLEN=len(directory),
                  GATELEN=len(layout.common),
                  **{k: s[k] for k in ('STATE','KIND','GATE','TABLES','LEAF')})
    offsets = {}
    start = RECORD+CORELEN
    for name, item in items.items():
        key = 'MAP' if name == 'FDF' else name
        params[key+'SLOT'] = DIRECTORY+slots[name][0]
        params[key+'DISK'] = position(start//RECORD)
        params[key+'COUNT'] = len(item.raw)//RECORD
        check(start+len(item.raw) <= len(disk) and len(item.raw) <= 0x800, 'staging overflow')
        offsets[name] = start
        disk[start:start+len(item.raw)] = item.raw
        start += len(item.raw)
    stats = dict(first_record_code=len(first), core_records=CORELEN//RECORD,
                 services_bytes=len(services), install_bridge_bytes=len(bridge),
                 candidate_directory_bytes=len(directory), private_catalog_bytes=len(pool),
                 common_bytes=len(layout.common), gateway_template_sha256=digest(layout.common),
                 providers={n: dict(first_record=offsets[n]//RECORD,
                                    records=len(i.raw)//RECORD, base=f'{slots[n][2]:04X}',
                                    recipe_bytes=len(i.record), image_sha256=digest(i.raw))
                            for n, i in items.items()})
    return disk, params, offsets, stats


def boot_case(work, args, layout, items, template, binding, split, request, fault, expected,
              display=True):
    original, params, offsets, stats = template
    dirlen = stats['candidate_directory_bytes']
    disk = original.copy()
    params = dict(params, SPLIT=split, REQUEST=int(request), DISPLAY=int(display),
                  INJECT={'live-directory': DIRECTORY+4, 'live-pool': POOL}.get(fault, 0),
                  ROOT=DIRECTORY)
    if fault.endswith('-read'):
        # One successful DMA from the last slot, then a track-range error.
        key = {'FDF-read': 'MAPDISK', 'ANSI-read': 'ANSIDISK', 'NDR-read': 'NDRDISK'}[fault]
        params[key] = position(DISKSIZE//RECORD-1)
    required = bool((binding[19] & 15) or binding[52])
    # Candidate slot attributes belong to the platform, never the module.
    slot = params['MAPSLOT']-RECORD
    disk[slot+9] = int(required)
    directory = DIRECTORY-RECORD
    model.put(disk, directory+14, 0)
    model.put(disk, directory+14, crc(disk[directory:directory+dirlen]))
    params['METACRC'] = crc(disk[directory:directory+dirlen] +
                            disk[POOL-RECORD:POOL-RECORD+params['POOLSIZE']])
    disk[BINDING-RECORD:BINDING-RECORD+64] = binding
    cold, labels = build(work, args, 'cold.mac', 0x100, **params)
    check(0x100+len(cold) < BINDING, 'cold code size')
    disk[RECORD:RECORD+len(cold)] = cold
    struct.pack_into('<BH', disk, layout.sym['DOCOLD']-RECORD, 0xc3, labels['START'])
    first, boot = build(work, args, 'first.mac', 0, CORELEN=CORELEN,
                        CORECRC=crc(disk[RECORD:RECORD+CORELEN]))
    check(len(first) <= RECORD and all(boot[k] == params[k] for k in ('READ', 'CRC16')),
          'boot layout drift')
    disk[:len(first)] = first
    if fault == 'core':
        disk[POOL-RECORD] ^= 1
    elif fault in items:
        disk[offsets[fault]+items[fault].writable] ^= 1
    else:
        check(fault in ('none', 'live-directory', 'live-pool') or fault.endswith('-read'), 'bad case')
    path = work/'disks/drivea.dsk'
    path.write_bytes(disk)
    run = subprocess.run([args.simulator, '-z', '-m', '00', '-d', 'disks'],
                         cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=10)
    traces = re.findall(rb'\[[A-Z0-9+!?-]*\]|!', run.stdout)
    check(run.returncode == 0 and traces == [expected.encode()] and path.read_bytes() == disk,
          f'{split:04X} {fault} expected {expected}: {run.stdout[-360:]!r}')
    timing = re.search(rb'CPU executed (\d+) t-states', run.stdout)
    check(timing, 'no cpmsim timing')
    return dict(split=f'{split:04X}', required_fdf=required, default_ansi=display,
                flags=binding[19], size_map=binding[52], request_ndr=request, fault=fault,
                cold_bytes=len(cold), t_states=int(timing[1]),
                trace=expected, disk_sha256=digest(disk), status='PASS')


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
    prior = json.loads(integrity.COMMON.read_text())
    check(digest(args.simulator.read_bytes()) == prior['simulator_sha256'], 'wrong cpmsim')
    modules, _ = model.layouts(args.workspace)
    pinned = json.loads((integrity.DATA/'results.json').read_text())
    standard = fdf_format.select_fdf(ROOT/'metadata/DISK.FDF', CCS).binding(0)
    check(standard[19] == 0xc0 and standard[52] == 0 and
          standard == (args.workspace/'build/z80pack/tables.bin').read_bytes()[16:80],
          'default binding drift')
    # Synthetic mapper witness from the split service trial.
    mixed = bytearray(64)
    mixed[16:22] = bytes([80, 2, 0, 0x4c, 1, 2])
    mixed[52:54] = bytes([1, 8])
    flags_only = bytearray(standard)
    flags_only[19] |= 4
    map_only = bytearray(standard)
    map_only[52] = 1
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work/'disks').mkdir()
        for drive in 'bcd':
            (work/f'disks/drive{drive}.dsk').write_bytes(bytes(DISKSIZE))
        layout = common.Layout(work, args, False)
        check(digest(layout.common) == prior['runs'][0]['sha256'], 'common image changed')
        items = {'FDF': fdf_item(work, args, modules['FDF'], layout.sym['TABLES'])}
        for name in ('ANSI', 'NDR'):
            items[name] = recipes.compile_item(work, args, modules[name], pinned['modules'][name])
        template = prepare(work, args, layout, items)
        cases = [(standard, False, 'none', '[BA+21]'),
                 (standard, False, 'FDF', '[BA+21]'),
                 (standard, False, 'ANSI', '[BR+01]'),
                 (standard, False, 'NDR', '[BA+21]'),
                 (standard, True, 'none', '[BA+N62]'),
                 (standard, True, 'NDR', '[BA+-21]'),
                 (mixed, False, 'none', '[FA+31]'),
                 (mixed, False, 'FDF', '[!F]'),
                 (mixed, False, 'ANSI', '[FR+11]'),
                 (mixed, True, 'none', '[FA+N72]'),
                 (mixed, True, 'NDR', '[FA+-31]'),
                 (standard, False, 'none', '[BM+01]', False),
                 (mixed, False, 'none', '[FM+11]', False),
                 (mixed, False, 'FDF-read', '[?!F]'),
                 (mixed, False, 'ANSI-read', '[F?R+11]'),
                 (mixed, True, 'NDR-read', '[FA+?-31]'),
                 (standard, False, 'FDF-read', '[BA+21]'),
                 (standard, False, 'NDR-read', '[BA+21]'),
                 (standard, False, 'live-directory', '[BA+!X]'),
                 (mixed, True, 'ANSI', '[FR+N52]'),
                 (flags_only, False, 'FDF-read', '[?!F]'),
                 (map_only, False, 'FDF-read', '[?!F]'),
                 (standard, False, 'live-directory', '[BM+!X]', False),
                 (standard, False, 'live-pool', '[BM+!X]', False),
                 (mixed, False, 'live-pool', '[FA+!X]'),
                 (mixed, False, 'core', '!')]
        runs = [boot_case(work, args, layout, items, template, b, split, *case)
                for split in (0xc000, 0x8000) for b, *case in cases]
    files = [Path(__file__).resolve(), *(Path(t.__file__) for t in
             (calls, common, integrity, recipes, model, fdf_format)),
             ROOT/'metadata/DISK.FDF', ROOT/'src/platform/z80pack/disk.mac',
             ROOT/'src/rsx/fdf.mac', *(integrity.SOURCE/f for f in integrity.FILES),
             integrity.BASELINE, integrity.COMMON, integrity.DATA/'results.json',
             common.DATA/'gates.mac', integrity.DATA/'verify.mac',
             *(recipes.DATA/f for f in ('manager.mac','receiver.mac','sha256.mac','crc.inc')),
             *sorted(DATA.glob('*.mac'))]
    print(json.dumps(dict(scope='Raw disk cold admission probe, prelinked catalog, polling',
                          assembler_sha256=digest(args.assembler.read_bytes()),
                          simulator_sha256=digest(args.simulator.read_bytes()),
                          sources={str(f.relative_to(ROOT)): digest(f.read_bytes()) for f in files},
                          layout=template[3], runs=runs), indent=2))


if __name__ == '__main__':
    main()
