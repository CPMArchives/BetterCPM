#!/usr/bin/env python3
"""Launch the Kaypro engineering image graphically on private writable disk copies."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from kaypro_control import compile_harness
from test_kaypro_hardware import config

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image-dir',type=Path,required=True)
    parser.add_argument('--emulator-home',type=Path,default=Path.home()/'CPM/VirtualKaypro')
    parser.add_argument('--work',type=Path,help='fresh session directory; preserves edits when emulator exits')
    parser.add_argument('--prepare-only',action='store_true')
    parser.add_argument('--utility-disk',type=int,help='mount this numbered utility data disk in B:')
    args=parser.parse_args()
    image=args.image_dir.resolve();home=args.emulator_home.resolve()
    candidate=json.loads((image/'candidate.json').read_text())
    model=candidate['model']
    utility=None
    if args.utility_disk is not None:
        media=json.loads((image/'utilities-manifest.json').read_text())['disks']
        if not 1<=args.utility_disk<=len(media):parser.error('utility disk number outside this disk set')
        utility=media[args.utility_disk-1]['disk']
    if args.work:
        work=args.work.resolve();work.mkdir(parents=True,exist_ok=False)
    else:
        parent=ROOT/'build/kaypro-sessions';parent.mkdir(parents=True,exist_ok=True)
        work=Path(tempfile.mkdtemp(prefix=model.lower()+'-',dir=parent))
    paths=[]
    for letter in 'ab':
        path=work/f'drive{letter}.logdisk'
        source=image/'disks'/(utility if letter=='b' and utility else f'drive{letter}.logdisk')
        shutil.copyfile(source,path);paths.append(path)
    classes=work/'classes';jar=home/'VirtualKaypro.jar'
    provenance=compile_harness(jar,classes)
    properties=config(home,work,model,paths)
    command=['java','-cp',os.pathsep.join(map(str,(classes,jar))),'VirtualKaypro',str(properties)]
    launch=work/'Launch.command'
    import shlex
    launch.write_text('#!/bin/sh\nset -eu\ncd '+shlex.quote(str(work))+'\nexec '+shlex.join(command)+'\n')
    launch.chmod(0o755)
    (work/'session.json').write_text(json.dumps({'model':model,'image_dir':str(image),'utility_disk':utility,
         'compatibility_id':candidate['contract']['compatibility_id'],'provenance':provenance},indent=2)+'\n')
    print(launch,flush=True)
    if not args.prepare_only:subprocess.run(command,cwd=work,check=True)


if __name__=='__main__':main()
