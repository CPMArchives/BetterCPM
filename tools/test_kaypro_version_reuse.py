#!/usr/bin/env python3
"""Reuse same-model identification evidence only for byte-identical utility files."""
import argparse,json,shutil,hashlib
from pathlib import Path
from component_registry import utility_identities
from kaypro_control import KayproSession,compile_harness
from test_kaypro_hardware import config
from test_kaypro_system import command


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image-dir',type=Path,required=True);p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--emulator-home',type=Path,default=Path.home()/'CPM/VirtualKaypro')
    a=p.parse_args();src=a.image_dir.resolve();base=a.baseline.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    candidate=json.loads((src/'candidate.json').read_text());model=candidate['model']
    prior=json.loads((base/'versions-result.json').read_text());assert prior['status']=='PASS' and prior['model'].upper()==model
    old={n:v for d in json.loads((base/'utilities-manifest.json').read_text())['disks'] for n,v in d['files'].items()}
    media=json.loads((src/'utilities-manifest.json').read_text())['disks'];reuse=[];changed={};records=[]
    for disk in media:
        for name,entry in disk['files'].items():
            if not name.endswith('.COM'):continue
            same=name in old and old[name]['cpm_sha256']==entry['cpm_sha256'] and name[:-4] in prior['utility_versions']
            records.append({'name':name,'sha256':entry['cpm_sha256'],'status':'REUSED' if same else 'FRESH'})
            if same:reuse.append(name[:-4])
            else:changed.setdefault(disk['disk'],[]).append(name[:-4])
    jar=a.emulator_home/'VirtualKaypro.jar';prov=compile_harness(jar,out/'classes');fresh=[];reg=utility_identities()
    for disk,names in changed.items():
        work=out/Path(disk).stem;work.mkdir()
        shutil.copyfile(src/'disks/drivea.logdisk',work/'drivea.logdisk');shutil.copyfile(src/'disks'/disk,work/'driveb.logdisk')
        screens=[]
        with KayproSession(jar,out/'classes',config(a.emulator_home,work,model,[work/'drivea.logdisk',work/'driveb.logdisk']),work) as s:
            s.wait_screen('A0>',45)
            for name in names:
                screen=command(s,'B:'+name+' /VER',timeout=180)
                version,revision=reg[name]
                assert f'{name} {version} ({revision:03d}' in screen
                screens.append(screen);fresh.append(name)
                print(f'PASS: Kaypro {model}: fresh {name} identification',flush=True)
        (work/'screens.txt').write_text('\n--- screen ---\n'.join(screens))
    assert len(reuse)+len(fresh)==len(records)
    report={'status':'PASS','model':model,'compatibility_id':candidate['contract']['compatibility_id'],
        'baseline_versions_sha256':hashlib.sha256((base/'versions-result.json').read_bytes()).hexdigest(),
        'reused_identical_files':reuse,'fresh_version_queries':fresh,'files':records,'provenance':prov}
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
