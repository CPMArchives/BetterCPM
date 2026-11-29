#!/usr/bin/env python3
"""Start IMSAI release media in a persistent, writable serial-only session."""
import argparse,hashlib,json,os,platform,shutil,subprocess,sys
from pathlib import Path

def main():
 root=Path(__file__).resolve().parent
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--emulator',type=Path);p.add_argument('--session',type=Path,default=root/'Session')
 for letter in 'cd':p.add_argument('--'+letter,choices=['Utilities-1','Utilities-2','Utilities-3'],help='remount selected Utilities volume; changed working media is backed up')
 p.add_argument('--prepare-only',action='store_true',help='prepare session and report command without starting emulator')
 a=p.parse_args();work=a.session.resolve();native=platform.system()=='Darwin' and platform.machine()=='arm64'
 bundled=root/'Host/prebuilt/macos-arm64/imsaisim'
 sim=a.emulator.resolve() if a.emulator else bundled if native and bundled.is_file() else root/'Host/build/imsai/imsaisim/imsaisim'
 if not sim.is_file():
  if a.emulator:p.error('emulator does not exist')
  subprocess.run([sys.executable,str(root/'Host/tools/imsai/prepare.py'),'--output',str(root/'Host/build/imsai')],check=True)
 (work/'disks').mkdir(parents=True,exist_ok=True);record=work/'mounts.json';mounts=json.loads(record.read_text()) if record.exists() else {}
 for letter,default in [('a','System'),('b','Work'),('c','Utilities-1'),('d','Utilities-2')]:
  selected=getattr(a,letter,None) or mounts.get(letter,default);dest=work/f'disks/drive{letter}.dsk'
  remount=letter in 'cd' and getattr(a,letter,None) and mounts.get(letter,default)!=selected
  if remount and dest.exists():
   data=dest.read_bytes();backup=work/'Backups'/('drive'+letter+'-'+hashlib.sha256(data).hexdigest()+'.dsk');backup.parent.mkdir(exist_ok=True)
   if not backup.exists():backup.write_bytes(data)
  if not dest.exists() or remount:shutil.copy2(root/'Media'/f'BetterCPM-1.3-IMSAI-{selected}.dsk',dest)
  mounts[letter]=selected
 record.write_text(json.dumps(mounts,indent=2)+'\n')
 (work/'disks/disk.map').write_text(''.join(f'drive{d}.dsk\n' for d in 'abcd'))
 for n in ['system.conf','diskdefs']:shutil.copy2(root/'Media'/n,work/n)
 command=[str(sim),'-z','-R','-M1','-f0','-c',str(work/'system.conf'),'-r',str(root/'Host/roms'),'-d',str(work/'disks')]
 print('Writable session:',work,flush=True)
 if a.prepare_only:print(json.dumps({'command':command,'mounts':mounts},indent=2));return
 env={k:v for k,v in os.environ.items() if not k.startswith(('SIO1.','SIO2.','MODEM.'))};env.update({'SIO1.portA.device':'STDIO','SIO1.portB.device':'','SIO2.portA.device':'','SIO2.portB.device':''})
 os.chdir(work);os.execve(str(sim),command,env)
if __name__=='__main__':main()
