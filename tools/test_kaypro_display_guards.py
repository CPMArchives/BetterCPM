#!/usr/bin/env python3
"""Native Kaypro providers require the platform bit and exact private binding."""
import argparse,json,shutil,struct
from pathlib import Path
from kaypro_control import KayproSession,compile_harness
from kaypro_media import image
from test_kaypro_hardware import config
from test_kaypro_system import command


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--emulator-home',type=Path,default=Path.home()/'CPM/VirtualKaypro')
    a=p.parse_args();src=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    candidate=json.loads((src/'candidate.json').read_text());model=candidate['model'];sides=1 if model=='II' else 2
    raw=(src/'display/ADM3A/ADM3A.RSX').read_bytes();meta=struct.unpack_from('<H',raw,30)[0]
    cap=raw.index(b'MCON',meta)+8;binding=meta+14
    bad=bytearray(raw);bad[cap]=1
    public=bytearray(raw);public[binding+1]=0;public[binding+2:binding+18]=bytes(16)
    foreign=bytearray(raw);foreign[binding+2]^=1
    jar=a.emulator_home/'VirtualKaypro.jar';prov=compile_harness(jar,out/'classes');results=[]
    for name,data in [('wrong-backend',bad),('public-native',public),('foreign-id',foreign)]:
        work=out/name;work.mkdir();shutil.copyfile(src/'disks/drivea.logdisk',work/'drivea.logdisk')
        (work/'driveb.logdisk').write_bytes(image(sides,bytes(160*128),[('BAD.RSX',bytes(data))]))
        with KayproSession(jar,out/'classes',config(a.emulator_home,work,model,[work/'drivea.logdisk',work/'driveb.logdisk']),work) as s:
            s.wait_screen('A0>',45)
            before=s.memory(6,2)
            screen=command(s,'RSX LOAD B:BAD','RSX module or profile error',180)
            if s.memory(6,2)!=before:raise AssertionError('Refused provider changed boundary')
            screen+='\n'+command(s,'RSX LIST','TPA available: 56K',180)
            if 'ADM3A : ' in screen:raise AssertionError('Refused provider was published')
            (work/'screen.txt').write_text(screen)
        results.append({'case':name,'status':'PASS','boundary_unchanged':True})
        print(f'PASS: Kaypro {model}: {name} refused',flush=True)
    (out/'result.json').write_text(json.dumps({'status':'PASS','model':model,'cases':results,'provenance':prov},indent=2)+'\n')


if __name__=='__main__':main()
