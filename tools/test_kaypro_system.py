#!/usr/bin/env python3
"""Exercise the common Kaypro core on disposable media with independent extraction."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import time

from kaypro_control import KayproSession, compile_harness, sha
from test_kaypro_hardware import config
from kaypro_media import parameters


def command(session, text, marker=None, timeout=90):
    session.paste(text+'\r')
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        screen=session.screen()
        echoes=list(re.finditer(r'^[AB]0> *'+re.escape(text)+r'[ _]*$',screen,re.M|re.I))
        echo=echoes[-1].end() if echoes else -1
        lines=screen.rstrip().splitlines()
        prompt=bool(lines and re.fullmatch(r'[AB]0> *[_ ]*',lines[-1].strip()))
        if echo>=0 and prompt:
            output=screen[echo:]
            if marker is None or marker in output:
                if 'FAIL' in output or 'CPX?' in output:
                    raise AssertionError(text+': guest failure:\n'+screen)
                return screen
        time.sleep(.1)
    raise AssertionError(text+': timed out:\n'+screen+'\n'+session.request('DEBUG','DEBUG'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image-dir',type=Path,required=True)
    parser.add_argument('--emulator-home',type=Path,default=Path.home()/'CPM/VirtualKaypro')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    image=args.image_dir.resolve()
    candidate=json.loads((image/'candidate.json').read_text())
    model='II' if candidate['profile']['profile']=='kaypro-ii' else 'IV'
    sides=1 if model=='II' else 2
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    (out/'diskdefs').write_text((image/'diskdefs').read_text())
    paths=[]
    for letter in 'ab':
        path=out/f'drive{letter}.logdisk'
        shutil.copyfile(image/f'disks/drive{letter}.logdisk',path)
        paths.append(path)
    before=paths[0].read_bytes()
    home=args.emulator_home.resolve();jar=home/'VirtualKaypro.jar'
    provenance=compile_harness(jar,out/'classes')
    (out/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    screens=[]
    try:
        with KayproSession(jar,out/'classes',config(home,out,model,paths),out) as session:
            screens.append(session.wait_screen('A0>',timeout=45))
            for text,marker in [('DIR','STAT'),('STAT MEM','Maximum loadable COM: 57344 bytes'),
                                ('AFILE','KAYPRO BDOS FILE IO PASS'),
                                ('AIO','KAYPRO BIOS IO PASS'),
                                ('ATPA','KAYPRO 56K TPA OVERWRITE PASS'),
                                ('RSX LOAD ECHO',None),('RSX LIST','ECHO : BDOS 199'),
                                ('AECHO','Hello from ECHO.RSX'),('RSX UNLOAD ECHO',None),
                                ('RSX LIST','TPA available: 56K')]:
                screens.append(command(session,text,marker,timeout=180))
                print(f'PASS: Kaypro {model}: {text}',flush=True)
            screens.append(command(session,'B:',None))
            screens.append(command(session,'A:ATPA','KAYPRO 56K TPA OVERWRITE PASS'))
            if not screens[-1].rstrip().splitlines()[-1].startswith('B0>'):
                raise AssertionError('Warm boot did not retain B:')
        error_out=out/'missing-media';error_out.mkdir()
        shutil.copyfile(image/'disks/drivea.logdisk',error_out/'drivea.logdisk')
        with KayproSession(jar,out/'classes',config(home,error_out,model,[error_out/'drivea.logdisk']),error_out) as session:
            session.wait_screen('A0>',timeout=45)
            error_screen=command(session,'AERR','KAYPRO MISSING MEDIA PASS',timeout=45)
            (error_out/'screen.txt').write_text(error_screen)
        (out/'screens.txt').write_text('\n--- screen ---\n'.join(screens))
        # Native SS/DS filesystem independently checked by cpmtools.
        extracted=out/'KAYPRO.DAT'
        subprocess.run(['cpmcp','-T','raw','-f','bettercpm-kaypro',str(paths[1]),
                        '0:KAYPRO.DAT',str(extracted)],cwd=out,check=True)
        expected=bytes(record^column for record in range(140) for column in range(128,0,-1))
        if extracted.read_bytes()!=expected:raise AssertionError('Host extracted data differs from guest pattern')
        last=paths[1].read_bytes()[40*sides*5120-512:40*sides*5120]
        pattern=bytes(column^0x5a for column in range(128,0,-1))
        if last!=bytes([0xe5])*384+pattern:
            raise AssertionError('Last physical sector RMW did not preserve neighboring quarters')
        reserved=parameters(sides)['off']*40*sides*128
        after=paths[0].read_bytes()
        if before[:reserved]!=after[:reserved]:raise AssertionError('Reserved system surface changed')
        # RSX scratch can leave deleted entries/free blocks. Verify each active system file.
        active=[]
        for name,record in candidate['files'].items():
            target=out/('verified-'+name)
            subprocess.run(['cpmcp','-T','raw','-f','bettercpm-kaypro',str(paths[0]),
                            '0:'+name,str(target)],cwd=out,check=True)
            if sha(target)!=record['cpm_sha256']:raise AssertionError('Active system file changed: '+name)
            active.append(name)
        for path in paths:
            subprocess.run(['fsck.cpm','-T','raw','-f','bettercpm-kaypro','-n',str(path)],cwd=out,check=True,
                           stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        result={'status':'PASS','model':model,'scope':'engineering common-core acceptance; not release qualification',
                'source_revision':candidate['contract']['source_revision'],
                'compatibility_id':candidate['contract']['compatibility_id'],
                'unloaded_com_bytes':57344,'file_io_records':140,'file_io_sha256':sha(extracted),
                'last_sector_rmw_neighbors_unchanged':True,'low_dma_and_fcb_guard':True,
                'invalid_requests_preserve_dma':True,'missing_media_bounded_error':True,
                'checked_system_surface_unchanged':True,'active_system_files_verified':active,
                'evidence':['stock-ROM cold boot','DIR','STAT MEM','B: multi-extent write/read/EOF',
                            'independent cpmtools extraction','TPA overwrite and WBOOT','ECHO load/call/unload',
                            'warm boot retains B:','independent filesystem checks']}
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    except Exception as error:
        (out/'screens.txt').write_text('\n--- screen ---\n'.join(screens))
        (out/'result.json').write_text(json.dumps({'status':'FAIL','model':model,'error':str(error)},indent=2)+'\n')
        raise
    print(f'PASS: Kaypro {model} common core, 56K, file I/O, TPA/WBOOT, RSX lifecycle',flush=True)


if __name__=='__main__':main()
