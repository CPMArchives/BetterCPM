#!/usr/bin/env python3
"""Native IMSAI installation, saved defaults, and independently booted media."""
import argparse, hashlib, json, os, re, shutil, subprocess, time
from pathlib import Path
from platform_release import HEADING
from test_imsai_system import Terminal
from startup_record import parse, choices
from fdf_format import select_fdf
from checked_system_package import validate

ROOT=Path(__file__).resolve().parents[1]
RESERVED=8*26*128
PAYLOAD=160*128

def sha(data): return hashlib.sha256(data).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--image-dir',type=Path,required=True);p.add_argument('--simulator',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
 p.add_argument('--collection',action='store_true',help='install the exact System volume, without engineering-only transients')
 a=p.parse_args();src=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
 info=json.loads((src/'candidate.json').read_text());checks=[]
 original=src/'disks/drivea.dsk'
 if a.collection:
  volumes=json.loads((src/'release/collection.json').read_text())['volumes']
  system,=[item for item in volumes if item['volume']=='System']
  original=src/'release'/system['image']
  assert sha(original.read_bytes())==system['sha256']
 master=original.read_bytes()
 def record(name,**extra):
  checks.append(dict(check=name,passed=True,**extra));(out/'progress.json').write_text(json.dumps(checks,indent=2)+'\n');print(name+' PASS',flush=True)
 def work(name,system=None):
  w=out/name;w.mkdir();shutil.copytree(src/'disks',w/'disks')
  for leaf in ['system.conf','diskdefs']:shutil.copy2(src/leaf,w/leaf)
  if system is not None:(w/'disks/drivea.dsk').write_bytes(system)
  return w
 def start(w):
  t=Terminal(a.simulator.resolve(),w)
  try:t.prompt()
  except BaseException:t.close();raise
  return t
 def finish(t):
  t.cursor=len(t.data);t.type_command('BYE /Y' if a.collection else 'BYE');t.expect('System halted');t.process.wait(timeout=5)
  if t.process.returncode:raise AssertionError('simulator exit')
 def command(t,text,question,answer,done):
  t.type_command(text);t.expect(question);os.write(t.master,answer);t.expect(re.escape(done));t.prompt()
 def install(t,text,answer=b'Y',done='System installed and verified.'):
  t.type_command(text);t.expect(r'Proceed \(Y/N\)\?');os.write(t.master,answer)
  if done:t.expect(re.escape(done))
  t.prompt()
 def copyfile(w,disk,name,data,user=0):
  f=w/name;f.write_bytes(data)
  subprocess.run(['cpmcp','-T','raw','-f','bettercpm-imsai',str(disk),str(f),str(user)+':'+name],cwd=w,check=True)
 def menu_ready(t):
  t.expect('Your choice:');t.expect(r'\[ \]\x08\x08');time.sleep(0.05)
 def save_all(t):
  t.type_command('CONFIG');menu_ready(t);os.write(t.master,b'S');menu_ready(t);os.write(t.master,b'B')
  t.expect(r'Save all current settings on system disk A: \(Y/N\)\?');os.write(t.master,b'Y');t.expect('All current settings saved and verified.')
  t.expect('Push ENTER for menu.');os.write(t.master,b'\r');menu_ready(t);os.write(t.master,b'\x03');t.prompt()
 def pds(t,enabled):
  t.type_command('CONFIG');t.expect('Your choice:');os.write(t.master,b'F')
  t.expect('Pending choices H/M/V: 2 '+('0 0' if enabled else '1 3'))
  os.write(t.master,b'B');t.expect('Pending choices H/M/V: 2 '+('1 0' if enabled else '0 3'))
  for value in ([1,2,3] if enabled else [0]):
   os.write(t.master,b'C');t.expect('Pending choices H/M/V: 2 '+('1 ' if enabled else '0 ')+str(value))
  t.expect('Your choice:');t.expect(r'\[ \]\x08\x08');time.sleep(0.05);os.write(t.master,b'\x03');t.expect(r'Select \[ A - F or S \]');t.expect('Your choice:')
  os.write(t.master,b'S');t.expect('Your choice:');os.write(t.master,b'A');t.expect(r'Save pending cold-boot changes on system disk A: \(Y/N\)\?');os.write(t.master,b'Y');t.expect('Pending cold-boot changes saved and verified.')
  t.expect('Push ENTER for menu.');os.write(t.master,b'\r');menu_ready(t);os.write(t.master,b'\x03');menu_ready(t);os.write(t.master,b'\x03');t.prompt()

 # Populate the destination with unrelated files, including another CP/M user.
 w=work('install',master);dest=w/'disks/driveb.dsk';dest.write_bytes(bytes([0xE5])*RESERVED+master[RESERVED:])
 keep=bytes((i*17+3)&255 for i in range(6272));copyfile(w,dest,'KEEP.DAT',keep);copyfile(w,dest,'USERONE.TXT',b'user one sentinel\r\n',1)
 destination_before=dest.read_bytes();(w/'destination-before.dsk').write_bytes(destination_before)
 t=start(w)
 try:
  t.send('CONFIG /SHOW','Saved logical-drive bindings:')
  install(t,'SYSGEN SYSTEM.SYS B:');finish(t)
 finally:t.close()
 installed=dest.read_bytes()
 assert installed[RESERVED:]==destination_before[RESERVED:],'SYSGEN altered destination filesystem'
 assert installed[:PAYLOAD]==master[:PAYLOAD],'installed payload differs from package'
 assert installed[PAYLOAD:RESERVED]==destination_before[PAYLOAD:RESERVED],'SYSGEN changed spare reserved records'
 record('native package installation',filesystem_preserved=True,spare_reserved_records_preserved=True,installed_sha256=sha(installed))

 # Mount only the installed image as A for a real ROM cold boot.
 w=work('installed-cold',installed);t=start(w)
 try:
  t.send('VER',HEADING);t.send('STAT MEM','Maximum loadable COM: 57344 bytes')
  if a.collection:
   assert original.read_bytes()==master
   record('installed System cold boot',default_max_com=57344)
   result=dict(status='PASS',system_sha256=sha(master),installed_sha256=sha(installed),
               simulator_sha256=sha(a.simulator.read_bytes()),checks=checks)
   (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
   print('PASS: IMSAI collection SYSGEN, populated filesystem and installed cold boot')
   return
  t.send('ATPA','IMSAI 56K TPA OVERWRITE PASS')
  command(t,'CONFIG /STARTUP="VER"','Save pending cold-boot changes',b'Y','Pending cold-boot changes saved and verified.')
  command(t,'CONFIG /IOBYTE=85','Save disk-boot IOBYTE',b'Y','Disk-boot IOBYTE saved; live unchanged.')
  t.send('CONFIG /SHOW','Live IOBYTE (decimal): 149');finish(t)
 finally:t.close()
 startup_image=(w/'disks/drivea.dsk').read_bytes()
 assert parse(startup_image[128:384],system_base=info['layout']['SYSTEM'])=='VER'
 mask=json.loads((src/'checked-package.json').read_text())['masks'];io_at=mask[-1][0]
 changed=[i for i,(x,y) in enumerate(zip(installed,startup_image)) if x!=y]
 assert all(128<=i<384 or i==io_at for i in changed),changed
 assert startup_image[io_at]==85
 record('saved startup and cold IOBYTE',changed_byte_count=len(changed),only_startup_and_IOBYTE_changed=True,live_IOBYTE_unchanged=True)

 # Native named formats/assignments, saved with CONFIG's all-settings path.
 w=work('save-bindings',startup_image)
 for letter in 'bc':(w/f'disks/drive{letter}.dsk').write_bytes(bytes([0xE5])*len(master))
 (w/'disks/drived.dsk').write_bytes(destination_before)
 t=start(w)
 try:
  assert HEADING.encode('ascii') in t.data,'saved startup did not run'
  t.send('CONFIG /SHOW','Live IOBYTE (decimal): 85')
  before_startup=t.data.count(HEADING.encode('ascii'));t.send('\x03');assert t.data.count(HEADING.encode('ascii'))==before_startup,'startup repeated on warm boot'
  t.send('CONFIG /LOGICAL=B /PHYSICAL=2 /FORMAT="IMSAI IBM 3740 243K"','Disk configuration changed')
  t.send('CONFIG /LOGICAL=C /PHYSICAL=1 /FORMAT="IMSAI IMSD2K runtime data"','Disk configuration changed')
  save_all(t);finish(t)
 finally:t.close()
 configured=(w/'disks/drivea.dsk').read_bytes();fmtfile=ROOT/'src/platform/imsai/IMSF77.FDF'
 expected={1:select_fdf(fmtfile,'IMSIBM').binding(2),2:select_fdf(fmtfile,'IMSD2K').binding(1)}
 binding=1024+info['layout']['TABLES']-info['layout']['SYSTEM']+16
 for d,value in expected.items():assert configured[binding+d*80:binding+d*80+64]==value,('saved binding',d)
 allowed=set(range(binding+80,binding+80+64))|set(range(binding+160,binding+160+64))
 assert all(i in allowed for i,(x,y) in enumerate(zip(startup_image,configured)) if x!=y),'CONFIG save touched non-binding bytes'
 record('native CONFIG runtime formats persisted',saved_bindings={str(k):v.hex() for k,v in expected.items()},only_binding_bytes_changed=True)

 # Independently cold boot saved bindings, perform BDOS file I/O, then clone them.
 c=work('configured-cold',configured)
 for letter in 'bcd':shutil.copy2(w/f'disks/drive{letter}.dsk',c/f'disks/drive{letter}.dsk')
 t=start(c)
 try:
  t.send('CONFIG /SHOW','Saved logical-drive bindings:');t.send('STAT MEM','Maximum loadable COM: 57344 bytes')
  t.send('AFILE','IMSAI BDOS FILE IO PASS')
  for letter in 'BCD':
   t.send(letter+':',drive=letter);t.send('DIR','IMSAI',drive=letter);t.send('\x03',drive=letter)
  t.send('A:')
  clone_before=(c/'disks/drived.dsk').read_bytes();(c/'clone-before.dsk').write_bytes(clone_before)
  install(t,'SYSGEN A: D:')
  t.send('SYSGEN A: SAVED.SYS','Package exported and verified.');finish(t)
 finally:t.close()
 clone=(c/'disks/drived.dsk').read_bytes();configured_after=(c/'disks/drivea.dsk').read_bytes()
 assert clone[:PAYLOAD]==configured[:PAYLOAD],'disk-to-disk install lost saved settings'
 assert clone[PAYLOAD:]==clone_before[PAYLOAD:],'disk-to-disk install changed filesystem or reserved spare bytes'
 # Verify files through independent host filesystem implementations.
 definitions=(src/'diskdefs').read_text()
 for ident in ['IMSIBM','IMSD2K']:
  f=select_fdf(fmtfile,ident);ids=','.join(str(v-1) for v in f.sector_ids)
  definitions+=f'\ndiskdef {ident.lower()}\n seclen 128\n tracks 77\n sectrk 26\n blocksize {f.block_bytes}\n maxdir {f.drm+1}\n skewtab {ids}\n boottrk {f.off}\n os 2.2\nend\n'
 (c/'diskdefs').write_text(definitions)
 data=bytes(record^column for record in range(140) for column in range(128,0,-1));file_checks=[]
 for logical,physical,fmt in [('B','c','imsibm'),('C','b','imsd2k'),('D','d','bettercpm-imsai')]:
  path=c/(logical+'-IMSAI.DAT');subprocess.run(['cpmcp','-T','raw','-f',fmt,str(c/f'disks/drive{physical}.dsk'),'0:IMSAI.DAT',str(path)],cwd=c,check=True);assert path.read_bytes()==data,logical
  with (c/(logical+'-fsck.txt')).open('w') as log:subprocess.run(['fsck.cpm','-T','raw','-f',fmt,'-n',str(c/f'disks/drive{physical}.dsk')],cwd=c,check=True,stdout=log)
  file_checks.append({'logical':logical,'physical':physical.upper(),'format':fmt,'bytes':len(data),'sha256':sha(data)})
 for user,name,expected_data in [(0,'KEEP.DAT',keep),(1,'USERONE.TXT',b'user one sentinel\r\n')]:
  extracted=c/('preserved-'+name)
  subprocess.run(['cpmcp','-T','raw','-f','bettercpm-imsai',str(c/'disks/drived.dsk'),str(user)+':'+name,str(extracted)],cwd=c,check=True)
  assert extracted.read_bytes()==expected_data,('populated file changed',user,name)
 exported=c/'SAVED.SYS';subprocess.run(['cpmcp','-T','raw','-f','bettercpm-imsai',str(c/'disks/drivea.dsk'),'0:SAVED.SYS',str(exported)],cwd=c,check=True)
 package=exported.read_bytes()[:20608];validate(package,json.loads((src/'checked-package.json').read_text()));assert package[128:]==configured[:PAYLOAD]
 record('saved-format cold boot and multi-extent files',files=file_checks,TPA=57344)
 record('native disk clone and package export',filesystem_preserved=True,clone_sha256=sha(clone),export_sha256=sha(package))

 cl=work('clone-cold',clone)
 for letter in 'bc':shutil.copy2(c/f'disks/drive{letter}.dsk',cl/f'disks/drive{letter}.dsk')
 t=start(cl)
 try:
  assert HEADING.encode('ascii') in t.data
  t.send('CONFIG /SHOW','Live IOBYTE (decimal): 85');t.send('STAT MEM','Maximum loadable COM: 57344 bytes');t.send('ATPA','IMSAI 56K TPA OVERWRITE PASS')
  t.send('CONFIG /SHOW','Saved logical-drive bindings:');finish(t)
 finally:t.close()
 record('independent configured-clone ROM boot',TPA=57344)

 # Optional command-state choices have their existing explicit RAM charge.
 w=work('enable-options',configured_after)
 for letter in 'bcd':shutil.copy2(c/f'disks/drive{letter}.dsk',w/f'disks/drive{letter}.dsk')
 t=start(w)
 try:pds(t,True);finish(t)
 finally:t.close()
 enabled=(w/'disks/drivea.dsk').read_bytes();assert choices(enabled[128:384],system_base=info['layout']['SYSTEM'])==(2,1,3)
 e=work('enabled-cold',enabled)
 for letter in 'bcd':shutil.copy2(w/f'disks/drive{letter}.dsk',e/f'disks/drive{letter}.dsk')
 from test_submit_xsub import marker
 program=marker(e);(e/'MARK.COM').write_bytes(program)
 subprocess.run(['cpmcp','-T','raw','-f','bettercpm-imsai',str(e/'disks/drived.dsk'),str(e/'MARK.COM'),'0:MARK.COM'],cwd=e,check=True)
 t=start(e)
 try:
  t.send('STAT MEM','Maximum loadable COM: 56704 bytes')
  t.send('VAR X=One;D:MARK %X%;VAR X=Two;D:MARK %X%','MARK: TWO')
  t.send('VAR X','X=Two');t.send('RSX LOAD NDR');t.send('NDR WORK D0:');t.send('WORK:MARK NAMED','MARK: NAMED');t.send('RSX UNLOAD NDR')
  t.send('PATH D0:');t.send('MARK PATH','MARK: PATH');t.send('A:PATH /DEFAULT')
  pds(t,False);finish(t)
 finally:t.close()
 restored=(e/'disks/drivea.dsk').read_bytes();assert choices(restored[128:384],system_base=info['layout']['SYSTEM'])==(2,0,0)
 r=work('restored-cold',restored);t=start(r)
 try:t.send('STAT MEM','Maximum loadable COM: 57344 bytes');t.send('CONFIG /SHOW','Live IOBYTE (decimal): 85');finish(t)
 finally:t.close()
 record('optional MCL VAR and PDS choices persisted',enabled_max_com=56704,default_max_com_restored=57344)

 # Refusal cases must leave every destination byte unchanged.
 negative=[]
 for mode in ['cancel','bad-package','missing-boot-file','readonly','physical-A','insufficient-reserved']:
  n=work('refuse-'+mode);target=n/'disks/driveb.dsk';target.write_bytes(destination_before)
  if mode=='bad-package':
   corrupt=bytearray((src/'SYSTEM.SYS').read_bytes());corrupt[128+1100]^=1
   subprocess.run(['cpmrm','-T','raw','-f','bettercpm-imsai',str(n/'disks/drivea.dsk'),'0:SYSTEM.SYS'],cwd=n,check=True);copyfile(n,n/'disks/drivea.dsk','SYSTEM.SYS',corrupt)
  if mode=='missing-boot-file':subprocess.run(['cpmrm','-T','raw','-f','bettercpm-imsai',str(target),'0:R3CACHE.RSX'],cwd=n,check=True)
  if mode=='readonly':target.chmod(0o444)
  before=target.read_bytes();source_before=(n/'disks/drivea.dsk').read_bytes();t=start(n)
  try:
   if mode=='cancel':install(t,'SYSGEN SYSTEM.SYS B:',answer=b'N',done=None)
   elif mode=='bad-package':t.send('SYSGEN SYSTEM.SYS B:','The system package is invalid')
   elif mode=='missing-boot-file':install(t,'SYSGEN SYSTEM.SYS B:',done='Matching RCP.CPX, R3PACK.RSX and R3CACHE.RSX required.')
   elif mode=='readonly':install(t,'SYSGEN SYSTEM.SYS B:',done='System installation failed')
   elif mode=='physical-A':
    t.send('CONFIG /LOGICAL=B /PHYSICAL=0 /FORMAT="BetterCP/M IMSAI FIF 224K"','Disk configuration changed');t.send('SYSGEN SYSTEM.SYS B:','Physical drive 0 is protected')
   else:
    t.send('CONFIG /LOGICAL=B /PHYSICAL=1 /FORMAT="IMSAI IMSD2K runtime data"','Disk configuration changed');t.send('SYSGEN SYSTEM.SYS B:','Destination reserved system area is too small')
   finish(t)
  finally:t.close()
  assert target.read_bytes()==before,mode+' changed target';assert (n/'disks/drivea.dsk').read_bytes()==source_before,mode+' changed system A';negative.append({'case':mode,'destination_unchanged':True,'system_A_unchanged':True})
 record('native installation refusal cases',cases=negative)
 assert (src/'disks/drivea.dsk').read_bytes()==master,'input master changed'
 # Deliver independently installed and configured, boot-tested media sets.
 media=out/'media';media.mkdir()
 for name,folder in [('installed',out/'installed-cold'),('configured',c),('configured-clone',cl)]:
  d=media/name;d.mkdir();shutil.copytree(folder/'disks',d/'disks');shutil.copy2(src/'system.conf',d/'system.conf');shutil.copy2(c/'diskdefs' if name!='installed' else src/'diskdefs',d/'diskdefs')
  if name=='installed':(d/'disks/drivea.dsk').write_bytes(installed)
 (media/'IMSAI-SAVED.SYS').write_bytes(package)
 report={'status':'PASS','milestone':'IMSAI-5','candidate_sha256':sha((src/'candidate.json').read_bytes()),'master_sha256':sha(master),'simulator_sha256':sha(a.simulator.read_bytes()),'checks':checks,'installed_sha256':sha(installed),'configured_sha256':sha(configured),'configured_clone_sha256':sha(clone),'saved_package_sha256':sha(package),'default_max_com':57344,'master_unchanged':True,'scope':'native install and persisted configuration; engineering media, not full release qualification'}
 (out/'result.json').write_text(json.dumps(report,indent=2)+'\n');print('PASS: IMSAI native installation, saved CONFIG, independent cold boots and 56 KiB TPA')
if __name__=='__main__':main()
