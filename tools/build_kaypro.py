#!/usr/bin/env python3
"""Build an isolated Kaypro engineering image from the common checked RAM core."""
import argparse
import binascii
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def compile_image(assembler):
    from kaypro_media import diskdefs, binding, image
    from build_ccp import assemble
    from build_checked_command_loader import build_stages
    from build_checked_resident_rsx import build_rsx_components
    from build_z80pack_image import normalized, symbols
    from checked_build_contract import assembly_constants
    from checked_carriers import selected_contract
    from checked_rsx_pack import bind_slot
    from startup_record import build as startup_record
    from system_layout import CONTEXT, LAYOUT as L
    if not CONTEXT or CONTEXT[0]['target'] != 'kaypro':
        raise ValueError('Kaypro compile requires its prepared profile')
    out = ROOT/'build/kaypro'
    out.mkdir(parents=True, exist_ok=False)
    platform = ROOT/'src/platform/kaypro'
    contract = selected_contract(assembler)
    identity = bytes.fromhex(contract['compatibility_id'])
    sides = 1 if CONTEXT[0]["profile"] == "kaypro-ii" else 2
    const = assembly_constants(contract)+f"KP_SIDES EQU {sides}\nKP_SPT EQU {40*sides}\n"
    read = lambda name: (ROOT/name).read_text(encoding='ascii')
    equ = lambda values, names: ''.join(f'{n} EQU 0{values[n]:04X}H\n' for n in sorted(names))

    def component(name, text, base, capacity, includes=None):
        def include(match):
            leaf = match[1]
            if leaf in (includes or {}):
                return expand(includes[leaf])
            if (platform/leaf).is_file():
                return expand((platform/leaf).read_text(encoding='ascii'))
            return match[0]
        def expand(source):
            return re.sub(r'^[ \t]*INCLUDE[ \t]+([\w.-]+)[ \t]*$', include, source, flags=re.M|re.I)
        data = assemble(assembler, const+expand(normalized(text)), out/(name+'.bin'), out/(name+'.lst'), base)
        if not 0 < len(data) <= capacity:
            raise ValueError(f'{name}: {len(data)} bytes, {capacity} available')
        return data

    for name in ('bdos', 'fileloader', 'rsxresolver', 'ccp', 'rcp_cpx'):
        subprocess.run([sys.executable, '-B', str(ROOT/'tools'/f'build_{name}.py'),
                        '--assembler', str(assembler)], check=True, cwd=ROOT)
    system = ROOT/'build/system'
    build_rsx_components(contract, assembler, system)
    loader = out/'command-loader'
    build_stages(loader, identity, assembler)
    # Retain the public BIOS/monitor/router and replace only the sector adapter.
    text = read('src/bios/bios.mac')
    start, end = text.index('BIOREAD:'), text.index('; LISTST') if '; LISTST' in text else text.index('BIOLSTST:')
    text = text[:start]+read('src/platform/kaypro/recordio.inc')+'\n'+text[end:]
    bios = bytearray(component('bios', text, L['BIOS'], L['FILE']-L['BIOS']))
    bs = symbols(out/'bios.lst')
    bc = symbols(ROOT/'build/bdos/bdos.lst')
    bioslinks = equ(bs, ('BIO_DRIVE','BIO_TRACK','BIO_SECTOR','BIO_DMA','BIO_QUART','BIO_PCYL','BIO_PSEC'))
    disk = component('disk', read('src/platform/kaypro/disk.mac'), L['DISK'], L['BIOS']-L['DISK'],
                     {'bioslinks.inc': bioslinks})
    ds = symbols(out/'disk.lst')
    core = equ(bc, ('UB_DMA','UB_DRIVE','UB_USERNO','UB_COLUMN','UB_LISTE'))
    ext = component('extensions', read('src/system/extens.mac'), L['EXTENSIONS'], L['DISK']-L['EXTENSIONS'],
                    {'core.inc':core, 'versions.inc':read('src/bdos/versions.inc')})
    es = symbols(out/'extensions.lst')
    gateway = component('gateway', read('src/system/gateway.mac'), L['SYSTEM'], L['BDOS']-L['SYSTEM'],
                        {'core.inc':core})
    # CPX controls and fixed-geometry discovery share a checked overlay.
    tail = read('src/bios/config.mac').split('CPTCOUNT EQU',1)[1].split('CF_GETPH:',1)[0]
    config = ('        INCLUDE layout.inc\n'+equ(es,('EX_RETURN','BCX_MVAL'))+
              '        ASEG\n        ORG LY_CFG\n'+
              '        JP AC_UNSUP\n'*3+'        JP BF_CPXCTL\n'+
              '        JP KC_API\n'+'        JP AC_UNSUP\n'*2+'AC_UNSUP: LD HL,2\n        RET\n'+
              equ(ds,('KD_OP','KD_PHY'))+read('src/platform/kaypro/control.inc')+'\nCPTCOUNT EQU'+tail+'\n        END\n')
    ctl = component('config',config,L['CONFIG'],1000)
    control = bind_slot(ctl.ljust(1024,b'\0'),identity)
    stage1 = (loader/'stage1.carrier').read_bytes()
    entry = (system/'R3ENTRY.RSX').read_bytes()
    for label,data in [('Z_EREL',stage1),('Z_ECTL',control),('Z_EENT',entry)]:
        at = bs[label]-L['BIOS']
        if bios[at] != 0x21 or len(data) != 1024:
            raise ValueError('checked loader fixup moved: '+label)
        struct.pack_into('<H',bios,at+1,binascii.crc_hqx(data,0xffff))
    tables = bytearray(224+512)
    # Two DPHs with a shared immutable DPB and shared active allocation vector.
    # The common BDOS rebuilds the ALV on a drive/user context change.
    for drive in range(2):
        struct.pack_into('<8H',tables,drive*80,0,0,0,0,L['DIRBUF'],
                         L['TABLES']+80*drive+17,L['TABLES']+192+16*drive,L['TABLES']+160)
        tables[80*drive+16:80*drive+80] = binding(sides,drive)
    if len(tables) > L['RSX_STATE']-L['TABLES']:
        raise ValueError('Kaypro staging buffer overlaps resident state')
    resident = bytearray(52*128)
    parts = [(L['SYSTEM'],gateway,L['BDOS']),
             (L['BDOS'],(ROOT/'build/bdos/bdos.bin').read_bytes(),L['EXTENSIONS']),
             (L['EXTENSIONS'],ext,L['DISK']), (L['DISK'],disk,L['BIOS']),
             (L['BIOS'],bios,L['FILE']),
             (L['FILE'],(system/'fileloader.bin').read_bytes(),L['TABLES']),
             (L['TABLES'],tables,L['RSX_STATE'])]
    for address,data,limit in parts:
        at = address-L['SYSTEM']
        if at < 0 or not data or address+len(data)>min(limit,L['SYSTEM']+len(resident)):
            raise ValueError(f'resident overlap at {address:04X}')
        resident[at:at+len(data)] = data
    stage2 = component('systemboot',read('src/platform/kaypro/systemboot.mac'),0x1000,620)
    # ROM loads records 1..7 at E300. Records 1/2 hold BCST; entry is E400.
    # A 20-byte stub at record 3 removes ROM/video, then relocates stage two to 1000H.
    stub = (b'\xdb\x1c\xe6\x7f\xd3\x1c\x21'+struct.pack('<H',0xe400+20)+b'\x11\x00\x10\x01'+
            struct.pack('<H',len(stage2))+b'\xed\xb0\xc3\x00\x10')
    boot = struct.pack('<2B3H',0x18,0xfe,0xe300,0xe400,7).ljust(128,b'\0')
    payload = bytearray(160*128)
    def put(record,data,capacity):
        if len(data)>capacity:
            raise ValueError(f'package slot overflow at {record}')
        payload[record*128:record*128+len(data)] = data
    put(0,boot,128)
    startup = 'SUBMIT STARTUP'
    put(1,startup_record(startup,system_base=L['SYSTEM']),256)
    put(3,stub+stage2,640)
    put(8,resident,52*128)
    put(60,stage1,1024)
    put(68,control,1024)
    put(76,entry,1024)
    put(84,(loader/'stage2.carrier').read_bytes(),2048)
    put(100,(system/'R3RESOL.RSX').read_bytes(),1024)
    put(108,(ROOT/'build/ccp/ccp.rlm').read_bytes(),52*128)
    payload = bytes(payload)
    (out/'bios.bin').write_bytes(bios)
    (out/'resident.bin').write_bytes(resident)
    (out/'system-tracks.bin').write_bytes(payload)
    from build_kaypro_config import build as build_config
    config_files = build_config(assembler,40*sides)
    files = config_files + [('RCP.CPX',(ROOT/'build/cpx/RCP.CPX').read_bytes()),
             ('R3PACK.RSX',(system/'R3PACK.RSX').read_bytes()),
             ('R3CACHE.RSX',(system/'R3CACHE.RSX').read_bytes()),
             ('STARTUP.SUB',b':VER /BANNER\r\n\x1a'),
             ('README.TXT',b'BetterCP/M Kaypro engineering image.\r\n'
              b'Use SUBMIT STARTUP to run the sample startup file.\r\n'
              b'Use :VER /BANNER to display it again.\r\n'
              b'This is the initial floppy-based test collection.\r\n\x1a')]
    util = ROOT/'build/utilities'
    util.mkdir(exist_ok=True)
    from build_stat import build as build_stat
    files.append(('STAT.COM',build_stat(assembler,util,target='kaypro',identity_state='development')))
    for name in ('path','ndr','batch','rsx_utilities','echo_rsx','rcp_transients'):
        subprocess.run([sys.executable,'-B',str(ROOT/'tools'/f'build_{name}.py'),
                        '--assembler',str(assembler)],cwd=ROOT,check=True)
    files += [('RSX.COM',(util/'RSX.COM').read_bytes()),
              ('ECHO.RSX',(ROOT/'build/rsx/ECHO.RSX').read_bytes())]
    files += [(name,(util/name).read_bytes()) for name in
              ('PATH.COM','NDR.COM','SUBMIT.COM','XSUB.COM','VER.COM')]
    files += [('NDR.RSX',(ROOT/'build/rsx/NDR.RSX').read_bytes()),
              ('BATCHIO.RSX',(ROOT/'build/rsx/BATCHIO.RSX').read_bytes())]
    for filename,source in [('AFILE.COM','filetest.mac'),('ATPA.COM','tpatest.mac'),('AIO.COM','iotest.mac')]:
        files.append((filename,component(filename[:-4].lower(),(platform/source).read_text(),0x100,4096)))
    io_source=(platform/'iotest.mac').read_text()
    error_source=io_source.replace('; @initial-read-check@',
        '        JP Z,KT_FAIL\n        CALL KT_CHECK\n        LD DE,KT_MISS\n        JP KT_PRINT\n')
    error_source=error_source.replace('KT_OK: DB',"KT_MISS: DB 'KAYPRO MISSING MEDIA PASS',13,10,'$'\nKT_OK: DB")
    files.append(('AERR.COM',component('aerr',error_source,0x100,4096)))
    files.append(('AECHO.COM',component('aecho',
        "        ASEG\n        ORG 0100H\n        LD C,199\n        CALL 5\n        JP 0\n        END\n",0x100,128)))
    files.append(('HELLO.COM',component('hello',
        "        ASEG\n        ORG 0100H\n        LD DE,MSG\n        LD C,9\n        CALL 5\n        JP 0\nMSG: DB 'KAYPRO STARTUP PASS',13,10,'$'\n        END\n",0x100,256)))
    from build_integrated_display import build as build_display
    display_reports={}
    for personality in ('ADM3A','VT52','ANSI'):
        carrier,report=build_display(ROOT,out/'display'/personality,'kaypro',personality,
                                     assembler,inline_cache=True)
        files.append((personality+'.RSX',carrier));display_reports[personality]=report
    (out/'display-reports.json').write_text(json.dumps(display_reports,indent=2)+'\n')
    from build_kaypro_dup import build as build_dup
    files.append(('DUP.COM',build_dup(assembler,util,target='kaypro',identity_state='development')))
    from build_kaypro_install import build as build_installer
    files.append(build_installer(component,payload,files,bs,sides))
    (out/'diskdefs').write_text(diskdefs(sides))
    disks = out/'disks'
    disks.mkdir()
    for drive in 'ab':
        raw = image(sides,payload,files if drive=='a' else [])
        (disks/f'drive{drive}.logdisk').write_bytes(raw)
    from build_kaypro_utilities import build as build_utilities
    build_utilities(assembler,out,sides,payload)
    if selected_contract(assembler) != contract:
        raise ValueError('Kaypro inputs changed during compilation')
    (out/'candidate.json').write_text(json.dumps({'target':'kaypro','model':'II' if sides==1 else 'IV','status':'engineering image; guest checks pending',
        'contract':contract,'layout':L,'profile':CONTEXT[0],
        'files':{name:{'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),
                      'cpm_sha256':hashlib.sha256(data.ljust((len(data)+127)//128*128,b'\x1a')).hexdigest()}
                 for name,data in files},
        'resident_parts':[{ 'address':a,'bytes':len(d),'limit':limit} for a,d,limit in parts],
        'boot_bytes':len(boot),'stage2_bytes':len(stage2)},indent=2)+'\n')
    print(out/'disks/drivea.logdisk')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work',type=Path)
    p.add_argument('--assembler',type=Path,default=Path.home()/'bin/z80asm')
    p.add_argument('--model',choices=('II','IV'),required=True)
    p.add_argument('--release',action='store_true',help='build with the assigned release identity')
    p.add_argument('--compile',action='store_true',help=argparse.SUPPRESS)
    a = p.parse_args()
    if a.compile:
        compile_image(a.assembler.resolve())
        return
    if not a.work:
        p.error('--work is required; use a fresh directory')
    from build_distribution import prepare_profile, source_identity
    from build_profiles import CONTEXT_ENV, PROFILES
    profile = PROFILES['kaypro-'+a.model.lower()]
    identity = source_identity(profile)
    if identity['assembler_sha256'] != __import__('hashlib').sha256(a.assembler.read_bytes()).hexdigest():
        p.error('use the source identity assembler at ~/bin/z80asm')
    root = prepare_profile(a.work.resolve(),'kaypro',identity,profile)
    environment = dict(os.environ)
    environment['BETTERCPM_IDENTITY_TARGET']='kaypro'
    environment['BETTERCPM_IDENTITY_STATE']='assigned' if a.release else 'development'
    environment[CONTEXT_ENV] = str(root/'build/profile/context.json')
    with (root/'build.log').open('w') as log:
        command=[sys.executable,'-B',str(root/'tools/build_kaypro.py'),'--compile',
                 '--assembler',str(a.assembler.resolve()),'--model',a.model]
        if a.release:
            command.append('--release')
        subprocess.run(command,cwd=root,env=environment,
                       stdout=log,stderr=subprocess.STDOUT,check=True)
    print(root/'build/kaypro')


if __name__ == '__main__':
    main()
