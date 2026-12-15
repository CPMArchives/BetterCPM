#!/usr/bin/env python3
"""Exercise a banked unified BDOS on a disposable CCS filesystem under cpmsim."""
import argparse
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

import banked_file_mutations as mutations
import check_banked_calls as calls
import check_banked_common as common
import check_banked_prototype as proto
import check_banked_rsx_bootstrap as boot
import check_banked_rsx_integrity as integrity
import check_banked_rsx_recipes as recipes
import fdf_format
import model_banked_rsx as model
from check_banked_calls import ROOT, ORIGIN, assemble, check, digest
from check_banked_prototype import MAXREC, RETURNCOM, SAVED, STAGE
from check_banked_rsx_bootstrap import RECORD, DISKSIZE, position
from check_banked_rsx_integrity import crc

DATA = ROOT/'docs/engineering/evidence/2.0-banked-files'
PLATFORM = ROOT/'src/platform/z80pack'
BDOS = ROOT/'src/bdos/unified.mac'
BIOS = ROOT/'src/bios/bios.mac'
CATALOG = ROOT/'metadata/DISK.FDF'
CORELEN = 0x6d00
STOCK_STACK = 40
BANKED_STACK = 64
STOCK_BYTES = 3447
TEST = bytes(range(128))+bytes(range(254,126,-1))


def equates(**values):
    return ''.join(f'{k} EQU {v}\n' for k, v in values.items())


def replace(source, start, end, body):
    check(source.count(start) == 1, f'ambiguous insertion {start}')
    i = source.index(start)
    return source[:i]+body+'\n'+source[source.index(end, i):]


def fixture_source(name, mutation, params):
    # Reuse the qualified Stage 4 clients, recovery and CRC sweep. Replace
    # only their disk-facing operations. No raw COM slots remain on A.
    source = (proto.DATA/(name+'.mac')).read_text()
    if name == 'system':
        source = source.replace('        LD HL,(RECORDS)', '        CALL FILESIZE\n        LD HL,(RECORDS)')
        source = replace(source, '; Load in 128-byte units', '        ; Sweep after', '        CALL LOADFILE')
        source = source.replace('WARMCOM:', 'WARMCOM: CALL RESETDMA')
        source = source.replace('FRESH:  LD HL,STAGE', 'FRESH:  XOR A\n        OUT (10),A\n        LD HL,STAGE')
        source = replace(source, '        CP 0F1H', 'CONSOLE:',
                         '        CP 0F2H\n        JP Z,DONE\n        JP FSBDOS')
        source = replace(source, 'DISK:   PUSH DE', '; A damaged candidate', '')
        source = source.replace("        LD A,'P'\nFINISH:", '''        LD HL,UB_STACK
        LD B,STACKLEN
        CALL DEPTH
        LD A,'P'
FINISH:''')
    else:
        source = replace(source, '        ; Read the fixed test record', "        LD A,'D'",
                         '        CALL FILETEST')
        source = source.replace('        ELSE\n        IF LOADED EQ 1',
                                '        ELSE\n        CALL AFTER\n        IF LOADED EQ 1')
        source = replace(source, 'DISK:   PUSH DE', 'REGCHECK:', (DATA/'client.mac').read_text())
        if mutation:
            params.update(mutation.params)
            extra = mutation.client((DATA/'mutate.mac').read_text())
            source = source.replace('        CALL FILETEST', '        CALL MSTART\n        CALL FILETEST')
            source = source.replace('        CALL AFTER', '        CALL AFTER\n        CALL MRETURN')
            source = source.replace('REGCHECK:', extra+'REGCHECK:')
    return source


def build(work, args, name, origin, mutation=None, **params):
    source = fixture_source(name, mutation, params)
    return assemble(work, args.assembler, name, equates(**params)+source, origin)


def unified(work, args, base, bios, system, stack=STOCK_STACK):
    # Keep the production source unchanged. Only the banked link can
    # spend more private space on the stack and shift the command state.
    end = base+STOCK_BYTES+stack-STOCK_STACK
    prefix = equates(LY_BDOS=base, LY_BIOS=bios, LY_SYS=system, LY_EXT=end,
                     LY_LERR=end-14, PATHMAX=6)
    source = BDOS.read_text().replace('        INCLUDE layout.inc', prefix)
    if stack != STOCK_STACK:
        line = '        REPT    40'
        check(source.count(line) == 1 and source.index('UB_STACK:') < source.index(line) <
              source.index('UB_STKTOP:'), 'unexpected BDOS stack declaration')
        source = source.replace(line, f'        REPT    {stack}')
    source = source.replace('        CSEG', '        ASEG').replace(
        '        .PHASE  UB_BASE', '        ORG UB_BASE').replace('        .DEPHASE', '')
    return assemble(work, args.assembler, 'unified', source, base)


def prepare(work, args, layout, item, fmt, stack, corrupt_pointer=False, *,
            stage=STAGE, sector=0x2400, bios_source=None, interactive=False, ndr_leaf=None):
    old, params, sizes, _ = proto.prepare(work, args, layout, item, corrupt_pointer, stage=stage,
                                             ndr_leaf=ndr_leaf)
    disk = bytearray(DISKSIZE)
    disk[:RECORD+boot.CORELEN] = old[:RECORD+boot.CORELEN]
    good = 1+CORELEN//RECORD
    end = good+2*params['PROVCOUNT']
    disk[good*RECORD:end*RECORD] = old[RECORD+boot.CORELEN:RECORD+boot.CORELEN+2*len(item.raw)]
    params.pop('TESTDISK')
    params.pop('COMDISK')
    params['GOODDISK'] = position(good)
    s = layout.sym
    tables = s['TABLES']
    check(s['DIRBUF'] == tables+576, 'DPH workspace drift')
    for i in range(4):
        binding = fmt.binding(i)
        check(len(binding) == 64 and not (binding[19] & 15 or binding[52]), 'requires FDF RSX')
        dph = struct.pack('<8H', 0, 0, 0, 0, s['DIRBUF'], tables+80*i+17,
                          tables+448+32*i, tables+320)+binding
        off = 0x2800-RECORD+tables-ORIGIN+i*80
        disk[off:off+80] = dph

    stock, _ = unified(work, args, 0xe2c8, 0xf591, 0xe1d0)
    check(stock == (args.workspace/'build/bdos/bdos.bin').read_bytes(), 'stock BDOS mismatch')
    bdos, ub = unified(work, args, 0x6000, 0x600, 0x1800, stack)
    check(len(bdos) == STOCK_BYTES+stack-STOCK_STACK and ub['UB_STKTOP']-ub['UB_STACK'] == stack
          and ub['UB_STKTOP'] <= ub['COM_ERR'] == 0x6000+len(bdos)-14, 'BDOS layout')
    params['STACKLEN'] = stack
    private = bytearray(bdos)
    private[ub['UB_STACK']-0x6000:ub['UB_STKTOP']-0x6000] = b'\x5a'*stack
    prefix = equates(UB_ENTRY=ub['UB_ENTRY'], UB_DRIVE=ub['UB_DRIVE'], INTERACTIVE=int(interactive),
                     **{k: params[k] for k in ('WINDOW', 'GATE', 'GET', 'PUT', 'RECORDS')})
    files, fs = assemble(work, args.assembler, 'files', prefix+(DATA/'files.mac').read_text(), 0x4600)
    params.update(UB_STACK=ub['UB_STACK'], FSBDOS=fs['FSBDOS'], RESETDMA=fs['RESETDMA'])
    if not interactive:
        params.update(FILESIZE=fs['FILESIZE'], LOADFILE=fs['LOADFILE'])
    links = equates(LY_BIOS=0x600, LY_DISK=0x800, LY_TAB=tables, LY_BUF=sector,
                    LY_TPA=ORIGIN, LY_CFG=0xc00, STOPIO=fs['STOPIO'])
    bios = BIOS.read_text()
    setters = bios[bios.index('BIOHOME:'):bios.index('  ; Patch 2026-09-01', bios.index('BIOHOME:'))]
    source = bios_source or (DATA/'bios.mac').read_text()
    source = source.replace('        INCLUDE setters.inc', setters)
    source = source.replace('        INCLUDE translate.inc', bios[bios.index('BIOSECTR:'):bios.index('MC_BASE:')])
    source = source.replace('        INCLUDE recordio.inc', (PLATFORM/'recordio.inc').read_text())
    vectors, bs = assemble(work, args.assembler, 'bios', links+source, 0x600)
    names = ('BIO_DRIVE','BIO_TRACK','BIO_SECTOR','BIO_DMA','BIO_QUART')
    mapper = (PLATFORM/'disk.mac').read_text().replace('        INCLUDE layout.inc', links)
    mapper = mapper.replace('        INCLUDE profile.inc', 'BP_CHECKED EQU 0')
    mapper = mapper.replace('        INCLUDE bioslinks.inc', equates(**{k: bs[k] for k in names}))
    slots = fmt.raw_record_map()
    mapper = mapper.replace('        INCLUDE bootfmt.inc', equates(ZB_SLOTS=len(slots)))
    mapper = mapper.replace('        DB ZB_MAP_BYTES', '        DB '+','.join(map(str, slots)))
    mapper = mapper.replace('        DB 8,80,2,0,0,0', f'        DB 5,{fmt.cylinders},{fmt.sides},0,0,0')
    driver, _ = assemble(work, args.assembler, 'mapper', mapper, 0x800)
    check(bytes(slots) in driver, 'truncated sector map')
    for name, addr, data, limit in [('bios',0x600,vectors,0x800), ('mapper',0x800,driver,0x1000),
                                    ('files',0x4600,files,0x5000), ('bdos',0x6000,private,0x100+CORELEN)]:
        check(addr+len(data) <= limit, f'{name} overlap')
        disk[addr-RECORD:addr-RECORD+len(data)] = data
        sizes[name] = len(data)
    return disk, params, sizes, end


def media(work, fmt, com, fault, mutation, *, warm=None, extra=()):
    """CCS 2.2, 2 KiB blocks, EXM 1. Fragment PROBE across alternating
    blocks and place its later directory entry before the first one."""
    check((fmt.block_bytes, fmt.drm, fmt.off, fmt.sector_bytes, fmt.raw_tracks) ==
          (2048, 63, 6, 256, 80), 'CCS geometry changed')
    path = work/'disks/driveb.dsk'
    raw = bytearray(b'\xe5'*fmt.image_bytes)
    slots = fmt.raw_record_map()

    def offset(record):
        track, slot = divmod(fmt.reserved_records+record, len(slots))
        return (track*len(slots)+slots[slot])*RECORD

    occupied = {0}

    def entry(index, name, block, chunk, group=0, user=0):
        check(0 <= user <= 31, 'bad user area')
        count = len(chunk)//RECORD
        blocks = list(range(block, block+2*((count+15)//16), 2))
        check(0 < count <= 256 and count*RECORD == len(chunk) and len(name) == 11,
              'bad extent')
        check(not occupied.intersection(blocks) and blocks[-1] <= fmt.dsm, 'block conflict')
        occupied.update(blocks)
        extent = group*2+int(count > 128)
        data = struct.pack('<B11s4B16s', user, name, extent, 0, 0, (count-1)%128+1, bytes(blocks))
        pos = offset(index//4)+(index%4)*32
        check(index <= fmt.drm and raw[pos] == 0xe5, 'directory conflict')
        raw[pos:pos+32] = data
        for i in range(count):
            pos = offset(blocks[i//16]*16+i%16)
            raw[pos:pos+RECORD] = chunk[i*RECORD:(i+1)*RECORD]

    entry(0, b'TEST    DAT', 1, TEST)
    if warm is not None:
        check(0 < len(warm) <= fmt.block_bytes and len(warm)%RECORD == 0, 'return command size')
        entry(2, b'RETURN  COM', 3, warm)
    if fault != 'missing':
        for i in range(0, len(com), 256*RECORD):
            group = i//(256*RECORD)
            entry(10-6*group, b'PROBE   COM', 2+32*group, com[i:i+256*RECORD], group)
    for index, name, block, data, *area in extra:
        # Optional user area for same-name commands on the search path.
        user, = area or [0]
        for i in range(0, len(data), 256*RECORD):
            group = i//(256*RECORD)
            entry(index+group, name, block+32*group, data[i:i+256*RECORD], group, user)
    if fault == 'gap':
        # Drop record 255 from EX=1. EX=3 still advertises 496 records.
        raw[offset(2)+2*32+15] = 127
    check(raw.count(TEST) == 1 and raw.index(TEST)%256 == 0, 'test sector placement')
    if mutation:
        mutation.seed(raw)
    path.write_bytes(raw)
    return path, raw


def diskdefs(fmt):
    skew = ','.join(str(i-1) for i in fmt.sector_ids)
    return f'''diskdef banked
 seclen 256
 tracks 80
 sectrk 18
 blocksize 2048
 maxdir 64
 skewtab {skew}
 boottrk 6
 os 2.2
end
'''


def program(body, records, split):
    com = bytearray(bytes(range(128))*records)
    check(0x100+len(body) < SAVED and len(body) < len(com), 'COM size')
    for i in range(records):
        struct.pack_into('<H', com, i*RECORD+8, i)
    com[:len(body)] = body
    com[-4:] = bytes((0x3e, 0xa7, 0xc9, 0x5a))  # LD A,A7h / RET / end marker
    com[split-0x101:split-0xff] = b'\x3c\xc3'
    com[0x6f00-0x100:0x7000-0x100] = bytes([0x5a])*256
    return com


def run_disks(work, args, disk, driveb, before, split, fault, expected, loaded, params, mutation):
    path = work/'disks/drivea.dsk'
    path.write_bytes(disk)
    run = subprocess.run([args.simulator, '-z', '-m', '00', '-d', 'disks'],
                         cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=15)
    traces = re.findall(rb'\[[A-Z0-9!]*\]', run.stdout)
    water = {}
    if expected.endswith('P]') and len(traces) == 1:
        tail = traces[0][-14:-2]
        check(re.fullmatch(rb'[A-F0-9]{12}', tail), f'bad stack trace: {traces}')
        keys = ('leaf', 'os', 'boot', 'exchange', 'client', 'bdos')
        water = dict(zip(keys, bytes.fromhex(tail.decode())))
        check((loaded or water['leaf'] == 0) and
              all(0 < water[k] < n for k, n in zip(keys, (256, 256, 256, 8, 128, params['STACKLEN']))
                  if loaded or k != 'leaf'),
              'stack guard reached')
        traces[0] = traces[0][:-14]+b'P]'
    check(run.returncode == 0 and traces == [expected.encode()] and path.read_bytes() == disk,
          f'{split:04X} {fault} expected {expected}: {run.stdout[-420:]!r}')
    after = driveb.read_bytes()
    offset = before.index(TEST)
    target = bytearray(before)
    if 'D' in expected:
        target[offset:offset+128] = bytes(range(255,127,-1))
    if mutation:
        mutation.apply(target)
    check(len(after) == len(target), 'B image size changed')
    if after != target:
        changes = [(i, x, y) for i, (x, y) in enumerate(zip(target, after)) if x != y]
        raise ValueError(f'{fault} unexpected disk changes (offset, expected, actual): {changes[:8]}')
    return traces, water, after


def trial(work, args, layout, template, split, records, viazero, fault, expected):
    original, constants, sizes, end = template
    disk = original.copy()
    params = dict(constants, SPLIT=split)
    loaded = fault != 'empty'
    candidate = end-params['PROVCOUNT']
    bad = position(DISKSIZE//RECORD-1 if fault == 'short-read' else candidate)
    damage = {'code': 1, 'directory': 2, 'pointer': 3}.get(fault, 0)
    if not loaded:
        disk[(candidate-params['PROVCOUNT'])*RECORD:end*RECORD] = bytes(2*sizes['provider'])
    # Assemble real COM code at 0100h and extend it with deterministic data.
    mutation = None
    if fault in mutations.CASES:
        check(records == MAXREC == 496, 'mutation fixture requires 62 KiB')
        mutation = mutations.Mutation(args.fmt, fault, layout.sym['TABLES']+320)
    clients = []
    for second in (0, 1):
        code, _ = build(work, args, 'transient', 0x100, mutation=mutation, SECONDCLIENT=second, SPLIT=split,
                        LAST=0x100+records*RECORD-1, CEILING=ORIGIN, SAVED=SAVED,
                        VIAZERO=int(viazero), LOADED=int(loaded))
        clients.append(code)
    body, warm = clients
    # RELOAD embeds the record count. Keep the same kernel for every case.
    check(len(warm) <= 1024, 'return client exceeds fixed slot')
    warm = warm.ljust(1024, b'\0')
    check(0x100+len(warm) < SAVED and RETURNCOM+len(warm) <= STAGE, 'warm client overlap')
    disk[RETURNCOM-RECORD:RETURNCOM-RECORD+len(warm)] = warm
    params['NUMWARM'] = len(warm)//RECORD
    com = program(body, records, split)
    # Runtime boot descriptor. The kernel is identical across all test
    # lengths and failure cases at a given split.
    struct.pack_into('<HHHBB', disk, params['RECORDS']-RECORD, 0, crc(com),
                     bad, damage, int(loaded))
    check(len(com) == records*RECORD, 'COM length changed')
    if fault == 'com':
        com[-2] ^= 1
    driveb, before = media(work, args.fmt, com, fault, mutation)
    kernel, labels = build(work, args, 'system', 0x100, **params)
    check(0x100+len(kernel) <= 0x600, 'kernel overlap')
    disk[RECORD:RECORD+len(kernel)] = kernel
    for dst, name in [('DOCOLD','START'), ('DOWARM','RESTART'), ('OSDISP','DISPATCH')]:
        struct.pack_into('<BH', disk, layout.sym[dst]-RECORD, 0xc3, labels[name])
    first, bootlabels = boot.build(work, args, 'first.mac', 0, CORELEN=CORELEN,
                                   CORECRC=crc(disk[RECORD:RECORD+CORELEN]))
    check(bootlabels['READ'] == params['READ'] and bootlabels['CRC16'] == params['CRC16']
          and len(first) == sizes['first'], 'reader changed')
    disk[:len(first)] = first
    check(len(disk) == DISKSIZE and body not in disk, 'unexpected A payload')
    traces, water, after = run_disks(work, args, disk, driveb, before, split, fault,
                                    expected, loaded, params, mutation)
    if (args.export and params['STACKLEN'] == BANKED_STACK and records == MAXREC
            and (fault == 'initializer' or mutation)):
        suffix = '-'+fault if mutation else ''
        folder = args.export/f'{split:04X}{suffix}'
        folder.mkdir(parents=True, exist_ok=False)
        (folder/'drivea.dsk').write_bytes(disk)
        (folder/'driveb.dsk').write_bytes(before)
        (folder/'diskdefs').write_text(diskdefs(args.fmt))
        (folder/'PROBE.COM').write_bytes(com)
        (folder/'RETURN.COM').write_bytes(warm)
    return dict(split=f'{split:04X}', records=records, module='STATEFUL' if loaded else None,
                termination=('JP 0' if viazero else 'BDOS 0') if 'W' in expected else None,
                kernel_sha256=digest(kernel), fault=fault, trace=traces[0].decode(),
                stacks=water, kernel_bytes=len(kernel), client_bytes=len(body),
                warm_bytes=len(warm), com_sha256=digest(com), disk_sha256=digest(disk),
                drive_b_before=digest(before), drive_b_after=digest(after),
                changed_bytes=sum(a != b for a, b in zip(before, after)), status='PASS',
                **({'mutation': mutation.report()} if mutation else {}))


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
    args.fmt = fdf_format.select_fdf(CATALOG, boot.CCS)
    previous = json.loads(integrity.COMMON.read_text())
    check(digest(args.simulator.read_bytes()) == previous['simulator_sha256'], 'wrong cpmsim')
    modules, _ = model.layouts(args.workspace)
    pinned = json.loads((integrity.DATA/'results.json').read_text())
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work/'disks').mkdir()
        for drive in 'cd':
            (work/f'disks/drive{drive}.dsk').write_bytes(bytes(DISKSIZE))
        layout = common.Layout(work, args, False)
        check(digest(layout.common) == previous['runs'][0]['sha256'], 'gateway drift')
        item = recipes.compile_item(work, args, modules['STATEFUL'], pinned['modules']['STATEFUL'])
        success = '[CITDL1HR2WAVL3P]'
        cases = [(496, True, 'empty', '[UITDMWAMP]'),
                 (480, True, 'initializer', success), (488, True, 'initializer', success),
                 (496, True, 'initializer', success), (496, False, 'short-read', '[CITDL1ER2WAVL3P]'),
                 (496, True, 'missing', '[CM]'), (496, True, 'gap', '[CF]'),
                 (497, True, 'size', '[CO]'), (496, True, 'com', '[CB]'),
                 (496, True, 'pointer', '[CITDL1HR2WX]'),
                 (496, True, 'code', '[CITDL1HR2WX]'), (496, False, 'directory', '[CITDL1HR2WX]')]
        cases.extend((496, case in ('rename', 'directory-full'), case, '[CITGDL1HR2WAYVL3P]')
                     for case in mutations.CASES)

        def suite(stack):
            template = prepare(work, args, layout, item, args.fmt, stack)
            damaged = prepare(work, args, layout, item, args.fmt, stack, corrupt_pointer=True)
            runs = [trial(work, args, layout, damaged if case[2] == 'pointer' else template, split, *case)
                    for split in (0xc000, 0x8000) for case in cases]
            for split in ('C000', '8000'):
                check(len({r['kernel_sha256'] for r in runs if r['split'] == split}) == 1,
                      'kernel changed between test cases')
            return template, runs

        control, baseline = suite(STOCK_STACK)
        template, runs = suite(BANKED_STACK)
        # Only the kernel depth counter and the private BDOS layout change.
        fields = ('kernel_sha256', 'disk_sha256')
        check(len(runs) == len(baseline) == 2*len(cases), 'missing stack comparison')
        for old, new in zip(baseline, runs):
            check(old.keys() == new.keys() and all(old[k] == new[k] for k in old if k not in fields),
                  f"stack comparison failed: {new['split']} {new['fault']}")
            new['control'] = dict(disk_sha256=old['disk_sha256'], kernel_sha256=old['kernel_sha256'],
                                  bdos_used=old['stacks'].get('bdos'))

    def private_hash(image):
        start = 0x6000-RECORD
        return digest(image[0][start:start+image[2]['bdos']])

    files = [Path(__file__).resolve(), *(Path(t.__file__) for t in
             (calls, common, integrity, recipes, boot, model, proto, fdf_format, mutations)), proto.RESOLVER,
             BDOS, BIOS, PLATFORM/'disk.mac', PLATFORM/'recordio.inc', CATALOG,
             *sorted(proto.DATA.glob('*.mac')),
             integrity.SOURCE/'stateful.mac', integrity.COMMON, integrity.DATA/'results.json',
             common.DATA/'gates.mac', integrity.DATA/'verify.mac',
             *(recipes.DATA/f for f in ('manager.mac','receiver.mac','sha256.mac','crc.inc')),
             boot.DATA/'first.mac', boot.DATA/'bridge.mac', *sorted(DATA.glob('*.mac'))]
    print(json.dumps(dict(scope='Banked unified BDOS, explicit B CCS files, polling, fixed STAT adapter',
                          assembler_sha256=digest(args.assembler.read_bytes()),
                          simulator_sha256=digest(args.simulator.read_bytes()),
                          sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in files},
                          provider_sha256=pinned['modules']['STATEFUL']['input_sha256'],
                          gateway_template_sha256=digest(layout.common),
                          gateway_sha256=digest(template[0][0x2800-RECORD:0x2800-RECORD+len(layout.common)]),
                          stock_bdos_sha256=digest((args.workspace/'build/bdos/bdos.bin').read_bytes()),
                          control_bdos_sha256=private_hash(control), private_bdos_sha256=private_hash(template),
                          control_stack=STOCK_STACK, banked_stack=BANKED_STACK,
                          ceiling=f'{ORIGIN:04X}', free_common=65536-ORIGIN-len(layout.common),
                          maximum_records=MAXREC, filesystem=boot.CCS,
                          sizes=template[2], runs=runs), indent=2))


if __name__ == '__main__':
    main()
