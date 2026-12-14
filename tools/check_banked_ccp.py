#!/usr/bin/env python3
"""Compare the shared CCP launch path on flat and banked cpmsim with controlled records."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from build_z80pack_image import symbols
from check_banked_calls import ROOT, ORIGIN, assemble, check, digest
from check_banked_common import Layout
from check_banked_files import BANKED_STACK, DATA as FILES, equates, unified
from system_layout import expand_layout

DATA = ROOT/'docs/engineering/evidence/2.0-ccp-launch'
CCP = ROOT/'src/ccp/ccp.mac'
EXT = ROOT/'src/system/extens.mac'
# Keep the packed ABI 1 NDR name range free, including during the warm gate.
NAMES, STACK = 256, 32
# name, command, caller drive/user, file drive (FCB numbering), lookup user,
# entry drive, exit method (RET, JP 0, Function 0, BIOS), read result
CASES = [
    ('local', 'x', 1, 0, 0, 0, 1, 0, 1),
    ('qualified', 'B17:x b:one.txt two.dat', 0, 31, 2, 17, 1, 1, 1),
    ('fallback', 'x b:one.txt two.dat', 1, 16, 1, 0, 1, 2, 1),
    ('long', 'x b:one.txt two.dat'.ljust(126)+'z', 1, 31, 0, 31, 1, 0, 1),
    ('bios', 'x', 1, 15, 0, 15, 1, 3, 1),
    ('read-error', 'B17:x', 0, 31, 2, 17, 1, 0, 2),
    ('oversize', 'x', 1, 16, 0, 16, 1, 0, 0),
    *((f'user-{user}', '3:x', 1, user, 0, 3, 1, 0, 1) for user in range(16, 32)),
]


def link(work, args, banked):
    build = args.workspace/'build'
    layout = (build/'profile/layout.inc').read_text()
    base = 0x1e00 if banked else 0xbb00
    mapping = json.loads((build/'profile/context.json').read_text())['symbols']
    if banked:
        mapping.update(LY_SYS=0x1800, LY_BDOS=0x6000, LY_BIOS=0x600, LY_FILE=0x4900,
                       LY_BUF=0x4b00, LY_EXT=0x6d8f, LY_TPA=ORIGIN)
        for key, value in mapping.items():
            layout = re.sub(rf'^{key}[ \t]+EQU[ \t]+[^\n]+', f'{key} EQU {value}', layout, flags=re.M)
    src = CCP.read_text().replace('        INCLUDE layout.inc', layout)
    src = src.replace('        CSEG\n        .PHASE  ', '        ASEG\n        ORG     ').replace('        .DEPHASE', '')
    src = src.replace('CCPBASE         EQU     0BB00H', f'CCPBASE EQU {base}')
    pds = build/'pds'
    src = src.replace('; @mcl-runtime-fixups@', (pds/'mcl-fixups.inc').read_text())
    size = json.loads((pds/'mcl-runtime.json').read_text())['size']
    src = src.replace('; @mcl-runtime-workspace@', f'        REPT {size}\n        DB 0\n        ENDM')
    body, _ = assemble(work, args.assembler, 'command', expand_layout(src), base)
    labels = symbols(work/'command.lst')
    check(labels['CCP_STKTOP'] == base+len(body) <= (0x4000 if banked else mapping['LY_TPA']), 'CCP overlap')
    bdos, ub = unified(work, args, mapping['LY_BDOS'], mapping['LY_BIOS'], mapping['LY_SYS'],
                       BANKED_STACK if banked else 40)
    check(mapping['LY_BDOS']+len(bdos) == mapping['LY_EXT'], 'BDOS size')
    if not banked:
        check(body == (build/'ccp/ccp.bin').read_bytes(), 'Standard CCP drift')
        check(bdos == (build/'bdos/bdos.bin').read_bytes(), 'Standard BDOS drift')
    return mapping, body, labels, bdos, ub


def jump(target):
    return b'\xc3'+target.to_bytes(2, 'little')


def trial(work, args, layout, linked, split, case):
    name, line, home, caller, fdrive, lookup, entry, how, result = case
    banked = bool(split)
    # A zero in the matrix requests one excess record, then ordinary EOF.
    ly, body, ccp, bdos, ub = linked
    system, ext, buf = ly['LY_SYS'], ly['LY_EXT'], ly['LY_BUF']
    top = ORIGIN if banked else 0x300  # controlled four-record limit on Standard
    limit = (top-256)//128
    s = layout.sym
    params = dict(SPLIT=split, BANKED=int(banked), CALLER=caller, HOME=home, LOOKUP=lookup,
                  FDRIVE=fdrive, ENTRYDRIVE=entry, HOW=how, PACKED=(caller%16)*16+home,
                  SYS=system, BUF=buf, ERR=ext-14, FCBADDR=ly['LY_FILE']+109, TOP=top, RECORDS=limit+int(result == 0),
                  READRESULT=result or 1, WANTERR=(result-1)%256, BIOS=s['BIOS'] if banked else ly['LY_BIOS'],
                  INITSP=s['BOUND']+NAMES+STACK if banked else system+0x74)
    params.update({k: ccp[k] for k in ('CCP_LOAD','CCP_RESTART','CCP_SNAPSHOT','CCP_UPPER','CCP_STKTOP')})
    params.update({k: ub[k] for k in ('UB_USERNO','UB_DRIVE','UB_DMA','UB_STANDARD','UB_ENTRY')})
    src = (DATA/'driver.mac').read_text()
    reader = ''
    if banked:
        params.update({k: s[k] for k in ('STATE','BOUND','XTOP','USERSP','TOUSER','PUT','WINDOW','GATE','WARM')})
        params.update(LY_FCB=ly['LY_FILE']+109, LY_BUF=buf, LY_SYS=system, LY_LERR=ext-14,
                      COREBDOS=5)
        original = EXT.read_text()
        reader = original[original.index('CL_NEXT:'):original.index('CL_ABORT:')]
        copy = '        LDIR\n        EX DE,HL\n        JR CL_NEXT'
        check(reader.count(copy) == 1 and reader.count('JP LY_COMDONE') == 1, 'review reader changes')
        reader = reader.replace(copy, '        JP COPYREC').replace('JP LY_COMDONE','JP FINISH')
    src = src.replace('        INCLUDE reader.inc', reader)
    driver, d = assemble(work, args.assembler, 'driver', equates(**params)+src, 0x800)
    code, _ = assemble(work, args.assembler, 'client', equates(**params)+(DATA/'client.mac').read_text(), 256)
    check(len(driver) <= 0x800 and len(code) <= 256 and len(line) <= 127, 'fixture overlap')
    expected = bytearray(164)
    expected[1:12] = expected[17:28] = b' '*11
    if 'one.txt' in line:
        expected[:12] = b'\x02ONE     TXT'
        expected[17:28] = b'TWO     DAT'
    tail = line[len(line.split()[0]):].upper().encode('ascii')
    expected[36] = len(tail)
    expected[37:37+len(tail)] = tail
    image = bytearray(65536)

    def put(addr, data):
        check(addr+len(data) <= len(image), 'image overflow')
        image[addr:addr+len(data)] = data

    put(0, jump(d['START']))
    put(5, jump(d['SERVICE']))
    put(0x800, driver)
    put(0x5000, code.ljust(256, b'\0')+expected)
    image[0x51ff] = 0xa7
    put(ccp['CCP_ENTRY'], body)
    put(ccp['CCP_COUNT'], bytes([len(line)])+line.encode('ascii'))
    put(ly['LY_BDOS'], bdos)
    if banked:
        put(ORIGIN, layout.common)
        put(s['OSBASE'], layout.os)
        put(s['OSDISP'], jump(d['DISPATCH']))
        put(s['DOWARM'], jump(d['RETURN']))
        put(system+0x74, jump(d['LOAD']))
    else:
        build = args.workspace/'build/z80pack'
        put(system, (build/'gateway.bin').read_bytes())
        put(ext, (build/'extensions.bin').read_bytes())
        put(ly['LY_BDOS'], jump(d['SERVICE']))
        put(ly['LY_BIOS']+3, jump(d['RETURN']))
    binary = b'\xff\x00\x00'+image
    (work/'trial.bin').write_bytes(binary)
    run = subprocess.run([args.simulator, '-z','-m','00','-d','disks','-x','trial.bin'],
                         cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=8)
    marker = '['+('M' if name == 'fallback' else '')+'S'+('C' if result == 1 else '')+('H' if how == 1 else '')+'W]'
    check(run.returncode == 0 and run.stdout.count(marker.encode()) == 1,
          f'{split:04X} {name} expected {marker}, saw {run.stdout[-350:]!r}')
    return dict(case=name, split=f'{split:04X}' if split else 'flat', records=params['RECORDS'],
                tail_bytes=len(tail), trace=marker, image_sha256=digest(binary))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--simulator', type=Path, required=True)
    args = parser.parse_args()
    args.simulator = args.simulator.resolve()
    if not args.assembler:
        parser.error('specify --assembler or put z80asm on PATH')
    args.assembler = args.assembler.resolve()
    baseline = json.loads((FILES/'results.json').read_text())
    for key in ('assembler', 'simulator'):
        check(digest(getattr(args, key).read_bytes()) == baseline[key+'_sha256'], 'wrong '+key)
    build = args.workspace/'build'
    ctx = json.loads((build/'profile/context.json').read_text())
    check(ctx['profile'] == 'cpmsim-fullram' and ctx['checked'] and
          digest((build/'profile/layout.inc').read_bytes()) == ctx['layout_sha256'], 'wrong profile')
    resident = json.loads((build/'z80pack/resident-rsx-results.json').read_text())
    contract = json.loads((build/'z80pack/resident-rsx-contract.json').read_text())
    check(resident['compatibility_id'] == contract['compatibility_id'] and
          contract['contract']['layout_sha256'] == ctx['layout_sha256'], 'mixed profiles')
    for name in ('gateway.bin', 'extensions.bin'):
        check(digest((build/'z80pack'/name).read_bytes()) == resident['component_hashes'][name],
              f'unchecked {name}')
    files = [Path(__file__).resolve(), *sorted(DATA.glob('*.mac')), CCP, EXT,
             ROOT/'src/system/gateway.mac', ROOT/'src/bdos/unified.mac',
             ROOT/'src/ccp/var.inc', ROOT/'src/ccp/ndr.inc', ROOT/'src/utilities/common/ndr-client.inc',
             ROOT/'tools/check_banked_files.py', ROOT/'tools/check_banked_common.py',
             ROOT/'tools/check_banked_calls.py', ROOT/'tools/system_layout.py',
             ROOT/'docs/engineering/evidence/2.0-common-review/gates.mac']
    for path in files:
        if 'src' in path.relative_to(ROOT).parts:
            check(path.read_bytes() == (args.workspace/path.relative_to(ROOT)).read_bytes(),
                  f'prepared source mismatch: {path.name}')
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work/'disks').mkdir()
        layout = Layout(work, args, False)
        flat, banked = (link(work, args, mode) for mode in (False, True))
        check(digest(layout.common) == baseline['gateway_template_sha256'], 'common gate drift')
        check(len(flat[1]) == len(banked[1]) and layout.sym['BOUND']+NAMES+STACK <= 65536, 'review placement')
        runs = [trial(work, args, layout, banked if split else flat, split, case)
                for split in (0, 0xc000, 0x8000) for case in CASES]
        print(json.dumps(dict(scope='CCP launch, controlled file records and warm restart, polling',
                              sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in files},
                              control={f: digest((build/f).read_bytes()) for f in
                                       ('z80pack/gateway.bin','z80pack/extensions.bin','bdos/bdos.bin',
                                        'profile/layout.inc','pds/mcl-fixups.inc','pds/mcl-runtime.json')},
                              ccp_bytes=len(banked[1]), flat_ccp_sha256=digest(flat[1]),
                              private_ccp_sha256=digest(banked[1]), common_bytes=len(layout.common)+STACK,
                              entry_stack_bytes=STACK, entry_stack_base=layout.sym['BOUND']+NAMES,
                              remaining=65536-layout.sym['BOUND']-STACK,
                              simulator_sha256=digest(args.simulator.read_bytes()),
                              assembler_sha256=digest(args.assembler.read_bytes()), runs=runs), indent=2))


if __name__ == '__main__':
    main()
