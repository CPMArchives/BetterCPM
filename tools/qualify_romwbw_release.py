#!/usr/bin/env python3
"""Run the exact RomWBW release candidate through independent private-image gates."""
import argparse,concurrent.futures,hashlib,json,os,subprocess,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
REQUIRED={'system','install','config','format','packages','package-io','mappings',
          'utilities','portable','console','compatibility','display','utility-bounds'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('workspace','simulator','rom','suite','output'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--jobs',type=int,default=3)
    a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    workspace=a.workspace.resolve();image=workspace/'build/romwbw'
    if not json.loads((image/'candidate.json').read_text()).get('release_candidate'):p.error('release build required')
    sim=a.simulator.resolve();rom=a.rom.resolve();common=['--image-dir',str(image),'--simulator',str(sim),'--rom',str(rom)]
    gates=[('system','test_romwbw_system',common),('install','test_romwbw_install',common),
           ('config','test_romwbw_config',common),('format','test_romwbw_format',common),
           ('packages','test_romwbw_package',common),('package-io','test_romwbw_package_io',common),
           ('mappings','test_romwbw_four_drives',common),('utilities','test_romwbw_utilities',common),
           ('portable','qualify_romwbw_portable',common),
           ('console','qualify_romwbw_console',common+['--suite',str(a.suite.resolve())]),
           ('compatibility','qualify_romwbw_compatibility',common+['--suite',str(a.suite.resolve())]),
           ('display','qualify_romwbw_display',['--workspace',str(workspace),'--simulator',str(sim),'--rom',str(rom)]),
           ('utility-bounds','test_romwbw_utility_bounds',['--image-dir',str(image)])]
    summary={'status':'RUNNING','system_sha256':hashlib.sha256((image/'system.img').read_bytes()).hexdigest(),
             'simulator_sha256':hashlib.sha256(sim.read_bytes()).hexdigest(),
             'rom_sha256':hashlib.sha256(rom.read_bytes()).hexdigest(),'gates':{}}
    def save():(out/'result.json').write_text(json.dumps(summary,indent=2)+'\n')
    def run(row):
        name,script,args=row
        with (out/(name+'.log')).open('w') as log:
            rc=subprocess.call([sys.executable,'-B',str(ROOT/'tools'/(script+'.py')),*args,'--output',str(out/name)],
                               cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        proof=out/name/'result.json';status='FAIL'
        if rc==0 and proof.exists():
            d=json.loads(proof.read_text())
            if d.get('status')=='PASS' and d.get('source_image_sha256',d.get('system_sha256'))==summary['system_sha256']:
                status='PASS'
        return name,{'status':status,'exit_code':rc,'result':name+'/result.json'}
    save()
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:
        futures=[pool.submit(run,row) for row in gates]
        for future in concurrent.futures.as_completed(futures):
            name,row=future.result();summary['gates'][name]=row;save();print(name,row['status'],flush=True)
    summary['status']='PASS' if set(summary['gates'])==REQUIRED and all(v['status']=='PASS' for v in summary['gates'].values()) else 'FAIL'
    save();print(summary['status']+': release gates',flush=True)
    if summary['status']!='PASS':raise SystemExit(1)


if __name__=='__main__':main()
