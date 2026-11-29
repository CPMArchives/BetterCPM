#!/usr/bin/env python3
"""Verify unpacked IMSAI release bytes, launcher persistence and offline source rebuild."""
import argparse,hashlib,json,os,pty,shutil,subprocess,sys,zipfile
from pathlib import Path
from qualify_imsai_required import AssistedTerminal
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
class Launcher(AssistedTerminal):
 def __init__(self,root,session):
  self.master,slave=pty.openpty();self.command=[sys.executable,str(root/'Run-IMSAI.py'),'--session',str(session)];self.process=subprocess.Popen(self.command,cwd=root,stdin=slave,stdout=slave,stderr=slave);os.close(slave);self.data=bytearray();self.cursor=0;self.work=session

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--packages',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--rebuild',action='store_true');a=p.parse_args();packages=a.packages.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
 ledger=json.loads((packages/'IMSAI-RELEASE.json').read_text());records=[]
 for asset in ledger['assets']:
  bundle=packages/asset['name'];assert sha(bundle)==asset['sha256']
  with zipfile.ZipFile(bundle) as z:
   assert z.testzip() is None
   assert len(z.namelist())==len(set(z.namelist())) and set(z.namelist())==set(asset['members'])
   assert all(not Path(n).is_absolute() and '..' not in Path(n).parts for n in z.namelist())
   for n,info in asset['members'].items():assert hashlib.sha256(z.read(n)).hexdigest()==info['sha256']
   z.extractall(out)
 root=out/'BetterCPM-1.3-IMSAI';src=out/'BetterCPM-source';media=root/'Media';before={p.name:sha(p) for p in media.glob('*.dsk')}
 # zipfile extraction does not retain Unix execute permission.
 for p in (root/'Host/prebuilt').rglob('*'):
  if p.is_file():p.chmod(0o755)
 for p in [root/'Run-IMSAI.command',src/'Host/prebuilt/macos-arm64/z80asm']:p.chmod(0o755)
 session=out/'persistence-session';command=[sys.executable,str(root/'Run-IMSAI.py'),'--session',str(session),'--prepare-only']
 subprocess.run(command,check=True,stdout=subprocess.DEVNULL)
 for d in 'abcd':
  p=session/f'disks/drive{d}.dsk';data=bytearray(p.read_bytes());data[-1]^=0x5a;p.write_bytes(data)
 mutated={d:sha(session/f'disks/drive{d}.dsk') for d in 'abcd'}
 subprocess.run(command,check=True,stdout=subprocess.DEVNULL);assert mutated=={d:sha(session/f'disks/drive{d}.dsk') for d in 'abcd'}
 d2=(session/'disks/drived.dsk').read_bytes();subprocess.run(command+['--d','Utilities-3'],check=True,stdout=subprocess.DEVNULL)
 assert sha(session/'disks/drived.dsk')==sha(media/'BetterCPM-1.3-IMSAI-Utilities-3.dsk')
 assert all(sha(session/f'disks/drive{d}.dsk')==mutated[d] for d in 'abc')
 assert (session/'Backups'/('drived-'+hashlib.sha256(d2).hexdigest()+'.dsk')).read_bytes()==d2
 subprocess.run(command,check=True,stdout=subprocess.DEVNULL);assert json.loads((session/'mounts.json').read_text())['d']=='Utilities-3'
 records.append('all four session disks preserved; explicit utility remount backs up modified disk')
 boot=out/'boot-session';t=Launcher(root,boot)
 try:
  t.expect(r'BetterCP/M 1\.3[^\r\n]*IMSAI');t.prompt('A');t.send('STAT MEM','Maximum loadable COM: 57344 bytes');t.send('PATH C0: D0:');t.type_command('HELP PIP');t.expect('Choice \\(.*Q\\):');os.write(t.master,b'Q');t.prompt('A');t.type_command('BYE /Y');t.expect('System halted');t.process.wait(timeout=10);assert t.process.returncode==0
 finally:t.close()
 assert before=={p.name:sha(p) for p in media.glob('*.dsk')};records.append('native launcher; real ROM; automatic IMSAI banner; 57344-byte capacity; HELP; clean BYE; templates unchanged')
 # Build the bundled offline simulator through the exact unpacked host kit.
 with (out/'offline-emulator.log').open('w') as f:subprocess.run([sys.executable,str(root/'Host/tools/imsai/prepare.py'),'--output',str(out/'offline-emulator')],stdout=f,stderr=subprocess.STDOUT,check=True)
 assert sha(out/'offline-emulator/imsaisim/imsaisim')==ledger['acceptance']['simulator_sha256'];records.append('offline emulator source reproduces accepted executable')
 if a.rebuild:
  with (out/'source-rebuild.log').open('w') as f:subprocess.run([sys.executable,'-B',str(src/'tools/build_imsai.py'),'--release','--collection','--work',str(out/'source-build')],cwd=src,stdout=f,stderr=subprocess.STDOUT,check=True)
  release=out/'source-build/profiles/imsai-fullram/imsai/build/imsai/release'
  for volume in ledger['collection']['volumes']:assert sha(release/volume['image'])==volume['sha256'],volume['image']
  records.append('Git-free matching Source ZIP rebuilds all four accepted release images')
 result={'status':'PASS','source_commit':ledger['source']['source_commit'],'checks':records,'assets':{v['name']:v['sha256'] for v in ledger['assets']},'unpacked_media_sha256':before,'launcher_transcript_sha256':sha(boot/'transcript.txt'),'scope':'Prepared additive 1.3 release; no publication performed'}
 (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print('PASS: unpacked IMSAI packages, source, offline emulator and persistent launcher')
if __name__=='__main__':main()
