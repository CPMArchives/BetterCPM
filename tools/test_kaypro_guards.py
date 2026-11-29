#!/usr/bin/env python3
"""Refuse corrupted command carriers before CCP entry on both Kaypro disk sets."""
import argparse,json,shutil
from pathlib import Path
from kaypro_control import KayproSession,compile_harness
from test_kaypro_hardware import config


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image-dir',type=Path,required=True)
    parser.add_argument('--emulator-home',type=Path,default=Path.home()/'CPM/VirtualKaypro')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();image=args.image_dir.resolve();out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    model=json.loads((image/'candidate.json').read_text())['model']
    home=args.emulator_home.resolve();jar=home/'VirtualKaypro.jar'
    provenance=compile_harness(jar,out/'classes');results=[]
    for name,at in [('stage1-crc',60*128+200),('stage2-crc',84*128+200),('stage1-identity',60*128+1000)]:
        work=out/name;work.mkdir()
        disk=work/'drivea.logdisk';raw=bytearray((image/'disks/drivea.logdisk').read_bytes())
        raw[at]^=1;disk.write_bytes(raw)
        with KayproSession(jar,out/'classes',config(home,work,model,[disk]),work) as session:
            screen=session.wait_screen('!',timeout=45)
            if 'A0>' in screen:raise AssertionError(name+': entered CCP')
            (work/'screen.txt').write_text(screen)
        if disk.read_bytes()!=raw:raise AssertionError(name+': changed failed media')
        results.append({'case':name,'status':'PASS','entered_ccp':False,'image_unchanged':True})
        print('PASS: Kaypro '+model+': '+name,flush=True)
    (out/'result.json').write_text(json.dumps({'status':'PASS','model':model,'provenance':provenance,'cases':results},indent=2)+'\n')


if __name__=='__main__':main()
