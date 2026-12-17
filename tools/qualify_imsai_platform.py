#!/usr/bin/env python3
"""Qualify an IMSAI engineering collection on the pinned real simulator.

Run from a source checkout after:
  python3 tools/build_imsai.py --collection --work /fresh/build
This is platform qualification, not a claim of 627 independent suite passes.
"""
import argparse,hashlib,json,shutil,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__)
 for n in ('build-root','simulator','suite','output'):p.add_argument('--'+n,type=Path,required=True)
 p.add_argument('--only',action='append',help='select a named gate for a fresh focused rerun')
 a=p.parse_args();root=a.build_root.resolve();src=root/'build/imsai';out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
 collection=json.loads((src/'release/collection.json').read_text());system=src/'release'/next(v['image'] for v in collection['volumes'] if v['volume']=='System')
 for v in collection['volumes']:assert sha(src/'release'/v['image'])==v['sha256']
 # Final collection view: same checked kernel, complete System filesystem.
 # Diagnostics stay on the separate engineering view for destructive probes.
 view=out/'collection-view';view.mkdir();shutil.copytree(src/'disks',view/'disks')
 for n in ('diskdefs','system.conf','bios.bin','bios.lst'):shutil.copy2(src/n,view/n)
 shutil.copy2(system,view/'disks/drivea.dsk')
 jobs=[('loader','qualify_imsai_loader.py',['--build-root',str(root)]),
       ('utilities','qualify_imsai_utilities.py',['--image-dir',str(src)]),
       ('console-boundaries','qualify_imsai_boundaries.py',['--image-dir',str(view)]),
       ('media-routing','qualify_imsai_media.py',['--image-dir',str(view)]),
       ('compatibility','qualify_imsai_compatibility.py',['--image-dir',str(view),'--suite',str(a.suite.resolve())]),
       ('suite-inventory','qualify_imsai_compatibility.py',['--catalogs','--image-dir',str(view),'--suite',str(a.suite.resolve())]),
       ('system','test_imsai_system.py',['--image-dir',str(src)]),
       ('adapter','test_imsai_adapter.py',['--image-dir',str(src)]),
       ('runtime-formats','test_imsai_runtime.py',['--image-dir',str(src)]),
       ('format-integrity','test_imsai_format.py',['--image-dir',str(src)]),
       ('collection-install','qualify_imsai_install.py',['--image-dir',str(src),'--collection']),
       ('native-install','qualify_imsai_install.py',['--image-dir',str(src)]),
       ('display-transport','test_imsai_display_transport.py',['--build-root',str(root)]),
       ('stage-unpack','test_imsai_stage_unpack.py',['--image-dir',str(src)]),
       ('shared-core','qualify_imsai_shared_core.py',['--imsai-root',str(root)])]
 if a.only:
  assert set(a.only)<=set(j[0] for j in jobs),'unknown gate'
  jobs=[j for j in jobs if j[0] in a.only]
 receipt={'status':'RUNNING','source':json.loads((root/'profile-state.json').read_text())['source'],
          'system_sha256':sha(system),'engineering_system_sha256':sha(src/'disks/drivea.dsk'),
          'simulator_sha256':sha(a.simulator.resolve()),'runner_sha256':sha(Path(__file__)),
          'gates':{},'limits':['Emulator qualification only; no physical IMSAI hardware run.',
          'Independent automatic groups and all twelve suite inventories; external/operator cards are not counted as passes.',
          'RDR:TTY uses the SIO serial receiver; absent reader routes return EOF. PUNCH remains a sink; no physical paper reader/punch/printer claim.',
          'Fixed FIF 77x26x128 media; runtime formats remain bounded by the adapter contract.']}
 def save():(out/'result.json').write_text(json.dumps(receipt,indent=2)+'\n')
 save()
 for name,tool,args in jobs:
  command=[sys.executable,'-B',str(ROOT/'tools'/tool),*args,'--output',str(out/name)]
  if name not in ('display-transport','shared-core','stage-unpack'):command+=['--simulator',str(a.simulator.resolve())]
  print('Running',name,flush=True)
  with (out/(name+'.log')).open('w') as log:run=subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
  row={'exit_code':run.returncode,'command':command,'tool_sha256':sha(ROOT/'tools'/tool),'log_sha256':sha(out/(name+'.log'))}
  if (out/name/'result.json').exists():row['receipt_sha256']=sha(out/name/'result.json')
  receipt['gates'][name]=row;save();print(name,'PASS' if not run.returncode else 'FAIL',flush=True)
 assert sha(system)==receipt['system_sha256'],'collection master changed'
 assert sha(src/'disks/drivea.dsk')==receipt['engineering_system_sha256'],'engineering master changed'
 receipt['status']='PASS' if all(r['exit_code']==0 for r in receipt['gates'].values()) else 'FAIL';save()
 print(receipt['status'],out/'result.json');return receipt['status']!='PASS'
if __name__=='__main__':raise SystemExit(main())
