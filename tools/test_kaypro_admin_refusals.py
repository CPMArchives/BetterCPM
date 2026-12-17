#!/usr/bin/env python3
"""Check reserved-surface and missing-media refusal before installation writes."""
import argparse,json,time
from pathlib import Path
from platform_release import KAYPRO_BANNER
from kaypro_control import KayproSession,compile_harness
from test_kaypro_hardware import config
from test_kaypro_admin import check_copy,ready,send


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image-dir',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--emulator-home',type=Path,default=Path.home()/'CPM/VirtualKaypro')
    a=p.parse_args();image=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    candidate=json.loads((image/'candidate.json').read_text());model=candidate['model']
    home=a.emulator_home.resolve();jar=home/'VirtualKaypro.jar';compile_harness(jar,out/'classes')
    results=[]
    for name in ('reserved-corruption','missing-media','source-target-refusal'):
        work=out/name;media=check_copy(image,work)
        if name=='reserved-corruption':
            raw=bytearray(media[0].read_bytes());raw[1023]^=1;media[0].write_bytes(raw)
        originals=[path.read_bytes() for path in media]
        mounted=media[:1] if name=='missing-media' else media
        started=time.monotonic()
        with KayproSession(jar,out/'classes',config(home,work,model,mounted),work) as s:
            # SUBMIT STARTUP creates and removes $$$.SUB on A: before SYSGEN.
            # Keep B: pinned to the pristine copy throughout the entire boot.
            s.wait_screen(KAYPRO_BANNER,120)
            ready(s)
            originals[0]=media[0].read_bytes()
            marker='SYSGEN failed;' if name!='source-target-refusal' else 'SYSGEN B: - user zero;'
            send(s,'SYSGEN A:' if name=='source-target-refusal' else 'SYSGEN B:',marker,timeout=90)
            screen=ready(s);(work/'screen.txt').write_text(screen)
        if any(path.read_bytes()!=before for path,before in zip(media,originals)):
            raise AssertionError(name+': refusal changed media')
        results.append({'case':name,'status':'PASS','media_unchanged':True,'seconds':round(time.monotonic()-started,2)})
        print(f'PASS: Kaypro {model}: {name}',flush=True)
    (out/'result.json').write_text(json.dumps({'status':'PASS','model':model,'cases':results},indent=2)+'\n')


if __name__=='__main__':main()
