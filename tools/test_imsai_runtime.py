#!/usr/bin/env python3
"""Exercise three live logical formats and physical assignments through BDOS."""
import argparse,hashlib,json,os,shutil,subprocess
from pathlib import Path
from test_imsai_system import Terminal
from fdf_format import select_fdf
ROOT=Path(__file__).resolve().parents[1]
def sha(data):return hashlib.sha256(data).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--image-dir',type=Path,required=True);p.add_argument('--simulator',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 image=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
 shutil.copytree(image/'disks',out/'disks');shutil.copy2(image/'system.conf',out/'system.conf')
 # Runtime test volumes have no preinstalled system-track or filesystem data.
 for letter in 'bcd':(out/f'disks/drive{letter}.dsk').write_bytes(bytes([0xE5])*256256)
 before=(out/'disks/drivea.dsk').read_bytes()
 t=Terminal(a.simulator.resolve(),out)
 try:
  t.prompt();t.send('IRUN','IMSAI RUNTIME MULTIFORMAT FILE IO PASS')
  for letter in 'BCD':
   t.send(letter+':',drive=letter);t.send('DIR','IMSAI',drive=letter);t.send('\x03',drive=letter);t.send('DIR','IMSAI',drive=letter)
  t.send('A:');t.send('STAT MEM','Maximum loadable COM: 57344 bytes')
  t.cursor=len(t.data);os.write(t.master,b'BYE\r');t.expect('System halted');t.process.wait(timeout=5)
  if t.process.returncode:raise AssertionError('simulator exit')
 finally:t.close()
 if b'FAIL' in t.data or b'CPX?' in t.data:raise AssertionError('guest failure')
 expected=bytes(record^column for record in range(140) for column in range(128,0,-1));records=[]
 defs=''
 for logical,physical,ident in [('B','c','IMSIBM'),('C','d','IMSD2K'),('D','b','IMSDREV')]:
  f=select_fdf(ROOT/'src/platform/imsai/IMSF77.FDF',ident)
  # Host cpmtools uses the physical raw layout with the same on-disk skew.
  ids=','.join(str(x-1) for x in f.sector_ids)
  defs+=f'diskdef {ident.lower()}\n seclen 128\n tracks 77\n sectrk 26\n blocksize {f.block_bytes}\n maxdir {f.drm+1}\n skewtab {ids}\n boottrk {f.off}\n os 2.2\nend\n'
 (out/'diskdefs').write_text(defs)
 for logical,physical,ident in [('B','c','IMSIBM'),('C','d','IMSD2K'),('D','b','IMSDREV')]:
  extracted=out/(ident+'.DAT');disk=out/f'disks/drive{physical}.dsk'
  subprocess.run(['cpmcp','-T','raw','-f',ident.lower(),str(disk),'0:IMSAI.DAT',str(extracted)],cwd=out,check=True)
  if extracted.read_bytes()!=expected:raise AssertionError('independent multi-format extraction failed '+ident)
  subprocess.run(['fsck.cpm','-T','raw','-f',ident.lower(),'-n',str(disk)],cwd=out,check=True,stdout=(out/(ident+'-fsck.txt')).open('w'))
  records.append({'logical_drive':logical,'physical_drive':physical.upper(),'format':ident,'bytes':len(expected),'file_sha256':sha(expected),'image_sha256':sha(disk.read_bytes())})
 if (out/'disks/drivea.dsk').read_bytes()[:8*26*128]!=before[:8*26*128]:raise AssertionError('A system tracks changed')
 result={'status':'PASS','scope':'runtime assignment and formats, not release qualification','command':t.command,'simulator_sha256':sha(a.simulator.read_bytes()),'system_image_sha256':sha(before),'source_formats_sha256':sha((ROOT/'src/platform/imsai/IMSF77.FDF').read_bytes()),'transcript_sha256':sha(t.data),'files':records,'checks':['three concurrent runtime formats','permuted logical-to-physical drive assignment','128 directory entries / 32-byte checksum vector','1 KiB and 2 KiB allocation blocks','six-sector and reverse skew','140-record cross-extent files','warm boot preserves bindings','independent cpmtools extraction and fsck','56 KiB maximum COM']}
 (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print('PASS: three runtime formats, reassigned drives, cross-extent files and warm boot')
if __name__=='__main__':main()
