#!/usr/bin/env python3
"""Build and qualify native-installed IMSAI engineering media locally."""
import argparse,hashlib,json,shutil,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--work',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--simulator',type=Path,required=True);p.add_argument('--assembler',type=Path,default=Path.home()/'bin/z80asm');a=p.parse_args()
 work=a.work.resolve();out=a.output.resolve()
 if work.exists() or out.exists():p.error('--work and --output must both be fresh')
 out.mkdir(parents=True)
 with (out/'build-driver.log').open('w') as log:subprocess.run([sys.executable,str(ROOT/'tools/build_imsai.py'),'--work',str(work),'--assembler',str(a.assembler.resolve())],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
 staged=work/'profiles/imsai-fullram/imsai';images=staged/'build/imsai'
 shutil.copytree(images,out/'candidate');shutil.copy2(staged/'build.log',out/'build.log');shutil.copy2(staged/'profile-state.json',out/'profile-state.json');shutil.copytree(staged/'build/profile',out/'profile')
 with (out/'installation-driver.log').open('w') as log:subprocess.run([sys.executable,str(ROOT/'tools/qualify_imsai_install.py'),'--image-dir',str(out/'candidate'),'--simulator',str(a.simulator.resolve()),'--output',str(out/'installation')],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
 result=json.loads((out/'installation/result.json').read_text());assert result['status']=='PASS'
 shutil.copytree(out/'installation/media',out/'media')
 (out/'media/README.txt').write_text("""IMSAI-5 bootable engineering media (BetterCP/M 1.3)

installed: native SYSGEN-installed, default command state, 56 KiB maximum COM.
configured: startup VER, IOBYTE 85, saved B -> physical C IBM-skew and
C -> physical B 2 KiB-block bindings; D retains the default system format.
configured-clone: native disk-to-disk clone, independently ROM cold-booted.
IMSAI-SAVED.SYS: native SYSGEN export of the configured system tracks.
Populated user data and diagnostics remain on these engineering disks.

Keep a private writable copy. To boot a media set from the source checkout:
  python3 tools/launch_imsai.py --media /path/to/media/installed --simulator /path/to/imsaisim/imsaisim
The simulator's sibling roms directory must contain the pinned MPU-A ROM;
--roms may supply an explicit path. The source contains tools/imsai/prepare.py
for rebuilding the pinned serial-only Z80 simulator without graphics libraries.
Type BYE to leave the simulator. These are not published release packages.
""")
 state=json.loads((out/'profile-state.json').read_text());receipt={'milestone':'IMSAI-5','status':'PASS; bootable engineering media, not release qualification','source_revision':state['source']['revision'],'simulator_sha256':sha(a.simulator.resolve()),'assembler_sha256':sha(a.assembler.resolve()),'candidate_sha256':sha(out/'candidate/candidate.json'),'native_installation_receipt_sha256':sha(out/'installation/result.json'),'maximum_default_com_bytes':57344,'media':{str(x.relative_to(out/'media')):sha(x) for x in sorted((out/'media').rglob('*')) if x.is_file()}}
 (out/'result.json').write_text(json.dumps(receipt,indent=2)+'\n')
 files={str(x.relative_to(out)):sha(x) for x in sorted(out.rglob('*')) if x.is_file() and x.name!='SHA256.json'};(out/'SHA256.json').write_text(json.dumps(files,sort_keys=True,indent=2)+'\n');print(out/'media')
if __name__=='__main__':main()
