#!/usr/bin/env python3
"""Boot a one-provider Stage 4 prototype from disposable raw cpmsim media."""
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
import check_banked_rsx_bootstrap as boot
import check_banked_rsx_integrity as integrity
import check_banked_rsx_recipes as recipes
import model_banked_rsx as model
from check_banked_calls import ROOT, ORIGIN, assemble, check, digest
from check_banked_rsx_bootstrap import RECORD, CORELEN, DISKSIZE, position
from check_banked_rsx_integrity import PLAN, WORKER, crc
from check_banked_rsx_recipes import DIRECTORY, SECOND, POOL, STAGE, MANAGER, SHA, RECEIVE

DATA = ROOT/'docs/engineering/evidence/2.0-bounded-prototype'
RESOLVER = ROOT/'src/system/rsxresol.mac'
RETURNCOM, SAVED = 0x1900, 0x700
MAXREC = (ORIGIN-0x100)//RECORD


def build(work, args, name, origin, **params):
    prefix = ''.join(f'{key} EQU {value}\n' for key, value in params.items())
    return assemble(work, args.assembler, name, prefix+(DATA/(name+'.mac')).read_text(), origin)


def prepare(work, args, layout, item, corrupt_pointer=False, *, stage=STAGE, ndr_leaf=None):
    s = layout.sym
    name = 'NDR' if ndr_leaf else 'STATEFUL'
    check(item.module.name == name, 'wrong provider for boot profile')
    roots = [recipes.catalog({name: item}, high) for high in (False, True)]
    primary, pool, slots = roots[0]
    secondary, other, candidates = roots[1]
    _, _, base = slots[name]
    fresh = candidates[name][2]
    check(pool == other and len(primary) == len(secondary) == 60 and
          base+len(item.raw) <= fresh and fresh+len(item.raw) <= model.STOP,
          'directory or placement drift')
    check(item.module.exports == ((b'NDR ' if ndr_leaf else b'STAT', 1, 0, 12, 0),), 'unreviewed service')
    shared = {k: s[k] for k in ('STATE','WINDOW','TRIAL','XTOP','MOVEBYTES','LEAF')}
    manager, _ = recipes.build(work, args, 'manager.mac', MANAGER, PRIMARY=DIRECTORY,
                               SECOND=SECOND, DIRLEN=len(primary), POOL=POOL, SLOTS=POOL,
                               POOLSIZE=len(pool), POOLCRC=crc(pool), NSLOTS=1,
                               PLAN=PLAN, STAGE=stage, **shared)
    sha, symbols = recipes.build(work, args, 'sha256.mac', SHA)
    worker, _ = assemble(work, args.assembler, 'verify',
                         (integrity.DATA/'verify.mac').read_text(), WORKER)
    receiver, _ = recipes.build(work, args, 'receiver.mac', RECEIVE, PLAN=PLAN,
                                VERIFY=WORKER, SHA256=SHA, HASH=symbols['HASH'])
    stat = base+item.module.exports[0][3]
    if ndr_leaf:
        check(not corrupt_pointer, 'STAT fault in NDR boot')
        leaf = ndr_leaf(work, args, s, base, item)
    else:
        leaf, _ = build(work, args, 'leaf', s['DOLEAF'], KIND=s['KIND'], RECEIVE=RECEIVE,
                        STAT=stat, WINDOW=s['WINDOW'], DAMAGED=base+(item.module.live[0]+1 if corrupt_pointer else 8))
    # Paint the private leaf stack before the first bank 2 call.
    bridge_source = (boot.DATA/'bridge.mac').read_text().replace(
        '        XOR A', '''        LD HL,07300H
        LD B,0
PAINT:  LD (HL),05AH
        INC HL
        DJNZ PAINT
        XOR A''')
    bridge, _ = assemble(work, args.assembler, 'bridge',
                         f"COLD EQU {s['COLD']}\n"+bridge_source, 0xc000)
    resolver = RESOLVER.read_text().replace('        INCLUDE layout.inc',
        'LY_SYS EQU 01800H\nLY_BDOS EQU 5\nLY_RSX EQU 01400H')
    resolver = resolver.replace('        CSEG', '        ASEG').replace(
        '        .PHASE  RRBASE', '        ORG RRBASE').replace('        .DEPHASE', '')
    rr, registry = assemble(work, args.assembler, 'resolver', resolver, 0x1400)
    first, reader = boot.build(work, args, 'first.mac', 0, CORELEN=CORELEN, CORECRC=0)
    check(len(first) <= RECORD and len(item.raw) <= 0x800, 'bootstrap limits')
    disk = bytearray(DISKSIZE)
    for address, data, limit in (
            (0x1400, rr, 0x1800), (0x2800, layout.common, 0x3000),
            (0x3000, bridge, 0x3100), (0x3100, leaf, 0x3200),
            (0x3200, receiver, 0x3400), (0x3400, layout.rsx, 0x3500),
            (0x3500, worker, 0x3700), (0x3900, sha, 0x3e00),
            (0x4000, layout.os, MANAGER), (MANAGER, manager, DIRECTORY),
            (DIRECTORY, primary, SECOND), (SECOND, secondary, POOL), (POOL, pool, 0x6000)):
        check(address+len(data) <= limit, 'core image overlap')
        disk[address-RECORD:address-RECORD+len(data)] = data
    # Stored images start immediately after the first record and fixed core.
    good = 1+CORELEN//RECORD
    candidate = good+len(item.raw)//RECORD
    test = candidate+len(item.raw)//RECORD
    disk[good*RECORD:candidate*RECORD] = item.raw
    disk[candidate*RECORD:test*RECORD] = item.raw
    disk[candidate*RECORD+item.writable] ^= 1
    disk[test*RECORD:(test+1)*RECORD] = bytes(range(RECORD))
    params = dict(READ=reader['READ'], CRC16=reader['CRC16'], STAGE=stage, MANAGE=MANAGER,
                  PRIMARY=DIRECTORY, SECOND=SECOND, GOODDISK=position(good),
                  TESTDISK=position(test), COMDISK=position(test+1),
                  RECORDS=0x1100, COMCRC=0x1102, BADDISK=0x1104, DAMAGE=0x1106, PROFILE=0x1107,
                  PROVCOUNT=len(item.raw)//RECORD, STAT=stat, RR_ENTRY=registry['RR_ENTRY'],
                  HEAD=0x1884, GATELEN=len(layout.common), RETURNCOM=RETURNCOM,
                  DIRLEN=len(primary), MAXREC=MAXREC,
                  **{k: s[k] for k in ('STATE','GATE','BOUND','BIOS','USERSP','TOUSER',
                     'XTOP','XSTACK','GET','PUT','WINDOW','KIND','VECTOR','S0','LEAF','ABORT')})
    sizes = dict(first=len(first), bridge=len(bridge), bank0_gateway=len(layout.os),
                 bank2_gateway=len(layout.rsx), resolver=len(rr), manager=len(manager),
                 receiver=len(receiver), verifier=len(worker), sha=len(sha), leaf=len(leaf),
                 directories=len(primary)+len(secondary), pool=len(pool), packet=len(item.packet),
                 provider=len(item.raw), common=len(layout.common))
    return disk, params, sizes, test+1


def trial(work, args, layout, template, split, records, viazero, fault, expected):
    original, constants, sizes, start = template
    disk = original.copy()
    params = dict(constants, SPLIT=split)
    loaded = fault != 'empty'
    candidate = start-1-params['PROVCOUNT']
    bad = position(DISKSIZE//RECORD-1 if fault == 'short-read' else candidate)
    damage = {'code': 1, 'directory': 2, 'pointer': 3}.get(fault, 0)
    if not loaded:
        disk[(candidate-params['PROVCOUNT'])*RECORD:(start-1)*RECORD] = bytes(2*sizes['provider'])
    # Assemble real COM code at 0100h and extend it with deterministic data.
    clients = []
    for second in (0, 1):
        code, _ = build(work, args, 'transient', 0x100, SECONDCLIENT=second, SPLIT=split,
                        LAST=0x100+records*RECORD-1, CEILING=ORIGIN, SAVED=SAVED,
                        VIAZERO=int(viazero), LOADED=int(loaded))
        clients.append(code)
    body, warm = clients
    warm = warm.ljust((len(warm)+127)//128*128, b'\0')
    check(0x100+len(warm) < SAVED and RETURNCOM+len(warm) <= STAGE, 'warm client overlap')
    disk[RETURNCOM-RECORD:RETURNCOM-RECORD+len(warm)] = warm
    params['NUMWARM'] = len(warm)//RECORD
    com = bytearray(bytes(range(128))*records)
    check(len(body) < len(com) and (start+records)*128 <= len(disk), 'COM size')
    com[:len(body)] = body
    com[-4:] = bytes((0x3e, 0xa7, 0xc9, 0x5a))  # LD A,A7h / RET / end marker
    com[split-0x101:split-0xff] = b'\x3c\xc3'
    com[0x6f00-0x100:0x7000-0x100] = bytes([0x5a])*256
    # Runtime boot descriptor. The kernel is identical across all test
    # lengths and failure cases at a given split.
    struct.pack_into('<HHHBB', disk, params['RECORDS']-RECORD, records, crc(com),
                     bad, damage, int(loaded))
    if fault == 'com':
        com[-2] ^= 1
    disk[start*RECORD:(start+records)*RECORD] = com
    kernel, labels = build(work, args, 'system', 0x100, **params)
    check(0x100+len(kernel) < 0x1000, 'kernel overlap')
    disk[RECORD:RECORD+len(kernel)] = kernel
    for dst, name in [('DOCOLD','START'), ('DOWARM','RESTART'), ('OSDISP','DISPATCH')]:
        struct.pack_into('<BH', disk, layout.sym[dst]-RECORD, 0xc3, labels[name])
    first, bootlabels = boot.build(work, args, 'first.mac', 0, CORELEN=CORELEN,
                                   CORECRC=crc(disk[RECORD:RECORD+CORELEN]))
    check(bootlabels['READ'] == params['READ'] and bootlabels['CRC16'] == params['CRC16']
          and len(first) == sizes['first'], 'reader changed')
    disk[:len(first)] = first
    path = work/'disks/drivea.dsk'
    path.write_bytes(disk)
    run = subprocess.run([args.simulator, '-z', '-m', '00', '-d', 'disks'],
                         cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=15)
    traces = re.findall(rb'\[[A-Z0-9!]*\]', run.stdout)
    water = {}
    if expected.endswith('P]') and len(traces) == 1:
        tail = traces[0][-12:-2]
        check(re.fullmatch(rb'[A-F0-9]{10}', tail), f'bad stack trace: {traces}')
        keys = ('leaf', 'os', 'boot', 'exchange', 'client')
        water = dict(zip(keys, bytes.fromhex(tail.decode())))
        check((loaded or water['leaf'] == 0) and
              all(0 < water[k] < n for k, n in zip(keys, (256, 256, 256, 8, 128))
                  if loaded or k != 'leaf'),
              'stack guard reached')
        traces[0] = traces[0][:-12]+b'P]'
    check(run.returncode == 0 and traces == [expected.encode()] and path.read_bytes() == disk,
          f'{split:04X} {fault} expected {expected}: {run.stdout[-420:]!r}')
    if args.export and records == MAXREC and fault == 'initializer':
        folder = args.export/f'{split:04X}'
        folder.mkdir(parents=True, exist_ok=False)
        (folder/'drivea.dsk').write_bytes(disk)
        (folder/'PROBE.COM').write_bytes(com)
        (folder/'RETURN.COM').write_bytes(warm)
    return dict(split=f'{split:04X}', records=records, module='STATEFUL' if loaded else None,
                termination=('JP 0' if viazero else 'BDOS 0') if 'W' in expected else None,
                kernel_sha256=digest(kernel), fault=fault, trace=traces[0].decode(),
                stacks=water, kernel_bytes=len(kernel), client_bytes=len(body),
                warm_bytes=len(warm), com_sha256=digest(com), disk_sha256=digest(disk),
                status='PASS')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path, help='checked cpmsim-fullram/z80pack root')
    parser.add_argument('--export', type=Path,
                        help='save successful 62 KiB disks and test clients in new split folders')
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--simulator', type=Path, required=True)
    args = parser.parse_args()
    if not args.assembler:
        parser.error('specify --assembler or put z80asm on PATH')
    args.assembler = args.assembler.resolve()
    args.simulator = args.simulator.resolve()
    previous = json.loads(integrity.COMMON.read_text())
    check(digest(args.simulator.read_bytes()) == previous['simulator_sha256'], 'wrong cpmsim')
    modules, _ = model.layouts(args.workspace)
    pinned = json.loads((integrity.DATA/'results.json').read_text())
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work/'disks').mkdir()
        for drive in 'bcd':
            (work/f'disks/drive{drive}.dsk').write_bytes(bytes(DISKSIZE))
        layout = common.Layout(work, args, False)
        check(digest(layout.common) == previous['runs'][0]['sha256'], 'gateway drift')
        item = recipes.compile_item(work, args, modules['STATEFUL'], pinned['modules']['STATEFUL'])
        template = prepare(work, args, layout, item)
        damaged = prepare(work, args, layout, item, corrupt_pointer=True)
        success = '[CITDL1HR2WVL3P]'
        cases = [(496, True, 'empty', '[UITDMWMP]'),
                 (480, True, 'initializer', success), (488, True, 'initializer', success),
                 (496, True, 'initializer', success), (496, False, 'short-read', '[CITDL1ER2WVL3P]'),
                 (497, True, 'size', '[CO]'), (496, True, 'com', '[CB]'),
                 (496, True, 'pointer', '[CITDL1HR2WX]'),
                 (496, True, 'code', '[CITDL1HR2WX]'), (496, False, 'directory', '[CITDL1HR2WX]')]
        runs = [trial(work, args, layout, damaged if case[2] == 'pointer' else template, split, *case)
                for split in (0xc000, 0x8000) for case in cases]
    for split in ('C000', '8000'):
        check(len({r['kernel_sha256'] for r in runs if r['split'] == split}) == 1,
              'kernel changed between test cases')
    files = [Path(__file__).resolve(), *(Path(t.__file__) for t in
             (calls, common, integrity, recipes, boot, model)), RESOLVER,
             integrity.SOURCE/'stateful.mac', integrity.COMMON, integrity.DATA/'results.json',
             common.DATA/'gates.mac', integrity.DATA/'verify.mac',
             *(recipes.DATA/f for f in ('manager.mac','receiver.mac','sha256.mac','crc.inc')),
             boot.DATA/'first.mac', boot.DATA/'bridge.mac', *sorted(DATA.glob('*.mac'))]
    print(json.dumps(dict(scope='Raw-slot COM prototype, polling, fixed STAT adapter',
                          assembler_sha256=digest(args.assembler.read_bytes()),
                          simulator_sha256=digest(args.simulator.read_bytes()),
                          sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in files},
                          provider_sha256=pinned['modules']['STATEFUL']['input_sha256'],
                          gateway_sha256=digest(layout.common), ceiling=f'{ORIGIN:04X}',
                          maximum_records=MAXREC, com_start_record=template[3],
                          sizes=template[2], runs=runs), indent=2))


if __name__ == '__main__':
    main()
