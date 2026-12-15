#!/usr/bin/env python3
"""Boot a banked CCP and run two commands from a disposable CCS filesystem."""
import argparse
import json
from pathlib import Path
import shutil
import struct
import tempfile

import banked_file_mutations as mutations
import check_banked_ccp as launch
import check_banked_files as fs
import check_banked_rsx_bootstrap as boot
from check_banked_calls import ROOT, ORIGIN, assemble, check, digest
from check_banked_files import CORELEN, RECORD, crc, equates, position, replace

DATA = ROOT/'docs/engineering/evidence/2.0-ccp-files'
STAGE, SECTOR, READER, LOADER, COMMAND = 0x1d00, 0xc00, 0x1180, 0x1900, 0x1e00
INITSP = ORIGIN + 1456 + launch.NAMES + launch.STACK
SUCCESS = '[CITDL1HR2WIAVL3P]'
RECOVER = ('missing', 'size', 'gap', 'com', 'io-abort')
CASES = [
    ('initializer', 496, 'JP 0', SUCCESS),
    ('return', 496, 'RET', SUCCESS),
    ('short-read', 496, 'BDOS 0', '[CITDL1ER2WIAVL3P]'),
    ('empty', 496, 'JP 0', '[UITDMWIAMP]'),
    ('missing', 496, None, '[CMWIK]'),
    ('size', 497, None, '[COWIK]'),
    ('gap', 496, None, '[CFWIK]'),
    ('io-abort', 496, None, '[CEWIK]'),
    ('com', 496, None, '[CBWIK]'),
    ('ccp', 496, None, '[CQ]'),
    ('no-return', 496, 'JP 0', '[CITDL1HR2WM]'),
    ('bad-return', 496, 'JP 0', '[CITDL1HR2WB]'),
    ('directory', 496, 'JP 0', '[CITDL1HR2WX]'),
    *((name, 496, 'JP 0', '[CITGDL1HR2WIAYVL3P]') for name in mutations.CASES),
]


def put(disk, address, data, limit):
    check(RECORD <= address and address+len(data) <= limit, f'overlap at {address:04X}')
    off = address-RECORD
    check(not any(disk[off:off+len(data)]), f'occupied slot at {address:04X}')
    disk[off:off+len(data)] = data


def kernel(work, args, params, profile=None):
    src = fs.fixture_source('system', None, {})
    src = replace(src, '        CALL FILESIZE', '        ; Sweep after',
                  '        JP INSTALLCCP\nSWEEPCOM:')
    src = replace(src, '; Install the page-zero jumps', '; Close public dispatch', '')
    errors = src[src.index('OVERSIZE:'):src.index('RESTART:')]
    check(errors.count('JP FINISH') == 2, 'review command failure exits')
    src = src.replace(errors, errors.replace('JP FINISH','JP CMDERROR'))
    src = src.replace('        JP LAUNCH', '        JP ENTERCOM')
    src = replace(src, 'WARMCOM:', 'FRESH:', 'WARMCOM: JP RESUMECCP')
    src = src.replace('        JP Z,ABORT', '''        JP Z,WARM
        CP 25
        JP Z,UB_ENTRY
        CP 32
        JP Z,UB_ENTRY''')
    if profile:
        src = profile.kernel(src)
    return assemble(work, args.assembler, 'system', equates(**params)+src, 0x100)


def loader(work, args, params, profile=None):
    # Preserve Standard's limit and EOF decisions. Use the isolated trial's
    # bank copy and handoff verbatim, with RESETDMA supplying logical DMA.
    ext = launch.EXT.read_text()
    reader = ext[ext.index('CL_NEXT:'):ext.index('CL_ABORT:')]
    copy = '        LDIR\n        EX DE,HL\n        JR CL_NEXT'
    check(reader.count(copy) == reader.count('JP LY_COMDONE') == 1, 'review CL_NEXT')
    reader = reader.replace(copy, '        JP COPYREC').replace('JP LY_COMDONE','JP LOADED')
    driver = (launch.DATA/'driver.mac').read_text()
    move = driver[driver.index('COPYREC:'):driver.index('FINISH: POP DE')]
    check(move.count('JP CL_NEXT') == 1, 'review record continuation')
    move = move.replace('JP CL_NEXT','JP NEXTREC')
    handoff = driver[driver.index('        LD A,(4)\n        LD (VECTORS+4)'):driver.index('USERDMA: DW')]
    src = (DATA/'launch.mac').read_text()
    for name, code in [('reader',reader), ('copy',move), ('handoff',handoff)]:
        src = src.replace('        INCLUDE '+name+'.inc', code)
    if profile:
        src = profile.loader(src)
    return assemble(work, args.assembler, 'launch', equates(**params)+src, LOADER)


def prepare(work, args, layout, item, linked, split, *, profile=None):
    ly, ccp, labels, bdos, ub = linked
    stage = COMMAND-len(item.raw)
    check(stage in (STAGE, STAGE-256), 'unsupported provider size')
    disk, params, sizes, end = fs.prepare(work, args, layout, item, args.fmt, fs.BANKED_STACK,
                                          stage=stage, sector=SECTOR, ndr_leaf=getattr(profile, 'ndr_leaf', None),
                                          bios_source=profile.bios() if profile else None,
                                          interactive=profile is not None)
    check(0x800+sizes['mapper'] <= SECTOR and SECTOR+1024 <= 0x1000, 'physical buffer')
    check(0x4600+sizes['files'] <= ly['LY_FILE'] and stage+len(item.raw) <= COMMAND, 'private slots')
    check(labels['CCP_ENTRY'] == COMMAND and len(ccp) <= 0x4000-COMMAND, 'CCP placement')
    bound = layout.sym['BOUND']
    floor = getattr(profile, 'floor', bound+launch.NAMES)
    check(floor in (bound, bound+launch.NAMES) and
          bound+launch.NAMES+launch.STACK == INITSP <= 65536, 'common stack')
    check(ub['UB_STACK'] == params['UB_STACK'] and len(bdos) == sizes['bdos'], 'mixed BDOS')
    # Boot at zero only once. Link a second copy of READ and CRC for all
    # later raw reads, including the refused service replacement.
    raw = (boot.DATA/'first.mac').read_text()
    raw = raw[raw.index('READ:'):].replace('        INCLUDE crc.inc', (fs.recipes.DATA/'crc.inc').read_text())
    code, rr = assemble(work, args.assembler, 'reader', '        ASEG\n        ORG 01180H\n'+raw, READER)
    put(disk, READER, code, 0x1200)
    sizes['raw_reader'] = len(code)
    padded = ccp.ljust((len(ccp)+127)//128*128, b'\0')
    check(COMMAND+len(padded) <= 0x4000 and end*RECORD+len(padded) < len(disk)-RECORD, 'CCP media')
    disk[end*RECORD:end*RECORD+len(padded)] = padded
    # No raw program slot or private copy of the second COM is installed.
    params.pop('RETURNCOM')
    if profile is None:
        params.pop('FILESIZE')
        params.pop('LOADFILE')
    params.update(SPLIT=split, READ=rr['READ'], CRC16=rr['CRC16'], UB_ENTRY=ub['UB_ENTRY'],
                  INSTALLCCP=LOADER, RESUMECCP=LOADER+3, ENTERCOM=LOADER+6, CMDERROR=LOADER+12, WARM=layout.sym['WARM'])
    body, k = kernel(work, args, params, profile)
    put(disk, 0x100, body, 0x600)
    sizes['kernel'] = len(body)
    for dst, name in [('DOCOLD','START'), ('DOWARM','RESTART'), ('OSDISP','DISPATCH')]:
        put(disk, layout.sym[dst], launch.jump(k[name]), layout.sym[dst]+3)
    params.update({n: k[n] for n in ('FAIL','FINISH','OVERSIZE','SWEEPCOM','RUNCRC','OPENED','RESTART')})
    params.update({n: labels[n] for n in ('CCP_ENTRY','CCP_STKTOP','CCP_SNAPSHOT','CCP_RESTART',
                                         'CCP_UPPER','CCP_LOAD','CCP_COUNT','CCP_DATA')})
    params.update(SYS=ly['LY_SYS'], LY_SYS=ly['LY_SYS'], LY_LERR=ub['COM_ERR'],
                  LY_FCB=ly['LY_FILE']+109, LY_BUF=ly['LY_BUF'], COREBDOS=ub['UB_ENTRY'],
                  CCPDISK=position(end), CCPRECS=len(padded)//128, CCPCRC=crc(padded),
                  INITSP=floor+launch.STACK, WARMCRC=0x1108, FAULT=0x110a,
                  READJP=ly['LY_BIOS']+40, INJP=ly['LY_BIOS']+10, OUTJP=ly['LY_BIOS']+13)
    for key in ('READJP','INJP','OUTJP'):
        check(disk[params[key]-1-RECORD] == 0xc3, 'private BIOS vector drift')
    adapter, entry = loader(work, args, params, profile)
    put(disk, LOADER, adapter, stage)
    put(disk, ly['LY_SYS']+0x74, launch.jump(LOADER+9), params['HEAD'])
    check(ly['LY_BUF']+128 <= 0x5000, 'record buffer overlap')
    for i, label in enumerate(('INSTALL','RESUME','COMTRANSFER','LOAD','REJECTEDCOM')):
        check(adapter[3*i:3*i+3] == launch.jump(entry[label]), 'unexpected launch vector')
    sizes.update(launch=len(adapter), ccp=len(ccp), ccp_padded=len(padded))
    return disk, params, sizes, end, digest(body), digest(adapter)


def client(work, args, second, split, records, loaded, exit_kind, mutation, recover):
    params = dict(SECONDCLIENT=int(second), SPLIT=split, LAST=0x100+records*RECORD-1,
                  CEILING=ORIGIN, SAVED=fs.SAVED, VIAZERO=int(exit_kind != 'BDOS 0'),
                  LOADED=int(loaded), INITSP=INITSP)
    src = ((DATA/'recovery.mac').read_text() if recover and second
           else fs.fixture_source('transient', mutation, params))
    check(src.count('        LD SP,07000H') == 1, 'entry stack')
    src = src.replace('        LD SP,07000H', (DATA/'check-entry.inc').read_text()+'        LD SP,07000H')
    if exit_kind == 'RET':
        src = src.replace('        JP 0\n', '        LD SP,INITSP-2\n        RET\n')
    args_page = bytearray(164)
    if second:
        args_page[1:12] = args_page[17:28] = b' '*11
    else:
        args_page[:12] = b'\2ONE     TXT'
        args_page[17:28] = b'TWO     DAT'
        tail = b' B:ONE.TXT TWO.DAT'
        args_page[36] = len(tail)
        args_page[37:37+len(tail)] = tail
    src = src.replace('        END\n', 'ARGS:\n'+mutations.directives(args_page)+'\n        END\n')
    data, _ = assemble(work, args.assembler, 'transient', equates(**params)+src, 0x100)
    check(0x100+len(data) < fs.SAVED, 'client overlaps stale service address')
    return data


def trial(work, args, template, split, fault, records, exit_kind, expected):
    original, p, sizes, end, kernel_hash, adapter_hash = template
    disk = original.copy()
    loaded = fault != 'empty'
    candidate = end-p['PROVCOUNT']
    if not loaded:
        disk[(candidate-p['PROVCOUNT'])*RECORD:end*RECORD] = bytes(2*sizes['provider'])
    if fault == 'ccp':
        disk[end*RECORD] ^= 1
    mutation = (mutations.Mutation(args.fmt, fault, args.alv, return_file=True)
                if fault in mutations.CASES else None)
    body, second = (client(work, args, flag, split, records, loaded, exit_kind, mutation, fault in RECOVER)
                    for flag in (False, True))
    com = fs.program(body, records, split)
    warm = bytearray(second.ljust((len(second)+127)//128*128, b'\0'))
    check(len(warm)+0x100 <= fs.SAVED, 'padded client overlap')
    bad = position(boot.DISKSIZE//RECORD-1 if fault == 'short-read' else candidate)
    struct.pack_into('<HHHBBH', disk, p['RECORDS']-RECORD, 0, crc(com), bad,
                     2 if fault == 'directory' else 0, int(loaded), crc(warm))
    disk[p['FAULT']-RECORD] = int(fault == 'io-abort')
    if fault == 'com':
        com[-2] ^= 1
    if fault == 'bad-return':
        warm[-1] ^= 1
    bpath, before = fs.media(work, args.fmt, com, fault, mutation,
                             warm=None if fault == 'no-return' else warm)
    first, _ = boot.build(work, args, 'first.mac', 0, CORELEN=CORELEN,
                          CORECRC=crc(disk[RECORD:RECORD+CORELEN]))
    check(len(disk) == boot.DISKSIZE and len(first) <= RECORD and body not in disk and
          second not in disk, 'unexpected A payload')
    disk[:len(first)] = first
    traces, water, after = fs.run_disks(work, args, disk, bpath, before, split, fault,
                                       expected, loaded, p, mutation)
    if args.export and fault == 'initializer':
        out = args.export/f'{split:04X}'
        out.mkdir(parents=True, exist_ok=False)
        (out/'diskdefs').write_text(fs.diskdefs(args.fmt))
        for name, data in [('drivea.dsk',disk), ('driveb.dsk',before), ('PROBE.COM',com),
                           ('RETURN.COM',warm), ('result.dsk',after)]:
            (out/name).write_bytes(data)
    return dict(split=f'{split:04X}', case=fault, records=None if fault == 'missing' else records,
                exit=exit_kind, trace=traces[0].decode(), return_bytes=None if fault == 'no-return' else len(warm),
                kernel_sha256=kernel_hash, adapter_sha256=adapter_hash, stacks=water,
                boot_sha256=digest(disk), before_sha256=digest(before), after_sha256=digest(after),
                changed_bytes=sum(x != y for x,y in zip(before, after)),
                **({'mutation':mutation.report()} if mutation else {}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--simulator', type=Path, required=True)
    parser.add_argument('--export', type=Path)
    args = parser.parse_args()
    if not args.assembler:
        parser.error('specify --assembler or put z80asm on PATH')
    args.assembler = args.assembler.resolve()
    args.simulator = args.simulator.resolve()
    args.fmt = fs.fdf_format.select_fdf(fs.CATALOG, boot.CCS)
    baseline = json.loads((fs.DATA/'results.json').read_text())
    control = json.loads((launch.DATA/'results.json').read_text())
    for proof in (baseline, control):
        for name, expected in proof['sources'].items():
            check(digest((ROOT/name).read_bytes()) == expected, f'rerun prerequisite for {name}')
    for key in ('simulator','assembler'):
        check(digest(getattr(args, key).read_bytes()) == baseline[key+'_sha256'], 'wrong '+key)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work/'disks').mkdir()
        for drive in 'cd':
            (work/f'disks/drive{drive}.dsk').write_bytes(bytes(boot.DISKSIZE))
        layout = fs.common.Layout(work, args, False)
        check(digest(layout.common) == baseline['gateway_template_sha256'], 'gateway drift')
        args.alv = layout.sym['TABLES']+320
        modules, _ = fs.model.layouts(args.workspace)
        pinned = json.loads((fs.integrity.DATA/'results.json').read_text())
        item = fs.recipes.compile_item(work, args, modules['STATEFUL'], pinned['modules']['STATEFUL'])
        linked = launch.link(work, args, True)
        check(digest(linked[1]) == control['private_ccp_sha256'], 'CCP drift')
        runs = []
        for split in (0xc000, 0x8000):
            template = prepare(work, args, layout, item, linked, split)
            runs.extend(trial(work, args, template, split, *case) for case in CASES)
    paths = [Path(__file__).resolve(), DATA/'launch.mac', DATA/'check-entry.inc', DATA/'recovery.mac',
             launch.DATA/'driver.mac', launch.DATA/'results.json', fs.DATA/'results.json']
    print(json.dumps(dict(scope='Shared CCP with two disk commands, cpmsim polling',
                          sources={str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in paths},
                          ccp_sha256=digest(linked[1]), sizes=template[2],
                          common_bytes=len(layout.common)+launch.STACK,
                          free_common=65536-layout.sym['BOUND']-launch.STACK,
                          simulator_sha256=baseline['simulator_sha256'],
                          assembler_sha256=baseline['assembler_sha256'], runs=runs), indent=2))


if __name__ == '__main__':
    main()
