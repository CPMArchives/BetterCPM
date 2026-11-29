#!/usr/bin/env python3
"""Call the actual resident adapter from a transient; verify all four images."""
import argparse,hashlib,json,os,shutil
from pathlib import Path
from test_imsai_system import Terminal

def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--image-dir',type=Path,required=True);p.add_argument('--simulator',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 image=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False);results=[]
 for mode in ['normal','missing','wrongsize','readonly']:
  work=out/mode;work.mkdir();shutil.copytree(image/'disks',work/'disks');shutil.copy2(image/'system.conf',work/'system.conf');before=[]
  for index,letter in enumerate('abcd'):
   disk=work/f'disks/drive{letter}.dsk';raw=bytearray(disk.read_bytes());raw[-256:-128]=bytes([0x40+index])*128;disk.write_bytes(raw);before.append(bytes(raw))
  t=Terminal(a.simulator.resolve(),work)
  try:
   t.prompt();t.cursor=len(t.data)
   os.write(t.master,('ITRAN'+('' if mode=='normal' else ' R' if mode=='readonly' else ' M')+'\r').encode())
   if mode!='normal':
    t.expect('READY ADAPTER FAULTS')
    for letter in 'abcd':
     disk=work/f'disks/drive{letter}.dsk'
     if mode=='missing':disk.rename(disk.with_suffix('.absent'))
     elif mode=='wrongsize':disk.write_bytes(bytes([0xE5])*127)
     else:disk.chmod(0o444)
    os.write(t.master,b'!')
   t.expect('IMSAI RESIDENT TRANSFER PASS')
   if mode=='normal':
    t.prompt();t.cursor=len(t.data);os.write(t.master,b'BYE\r')
   t.expect('System halted');t.process.wait(timeout=5)
   if t.process.returncode:raise AssertionError('simulator exit '+mode)
  finally:t.close()
  if b'FAIL' in t.data or b'CPX?' in t.data:raise AssertionError('guest failure '+mode)
  drives=[]
  for index,letter in enumerate('abcd'):
   disk=work/f'disks/drive{letter}.dsk';actual=(disk.with_suffix('.absent') if mode=='missing' else disk).read_bytes();expected=bytearray(before[index])
   if mode=='normal':expected[-128:]=bytes([0xC0+index])*128
   elif mode=='wrongsize':expected=bytearray(bytes([0xE5])*127)
   if actual!=expected:raise AssertionError('unexpected whole-media change '+mode+' '+letter)
   drives.append({'drive':letter.upper(),'before_sha256':sha(before[index]),'after_sha256':sha(actual),'expected_sha256':sha(expected),'whole_image_matches':True})
  result={'mode':mode,'passed':True,'command':t.command,'transcript_sha256':sha(t.data),'drives':drives};(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');results.append(result);print(mode+' PASS',flush=True)
 report={'status':'PASS','scope':'actual assembled resident transfer adapter','simulator_sha256':sha(a.simulator.read_bytes()),'candidate_sha256':sha((image/'candidate.json').read_bytes()),'fixture_sha256':sha((image/'itran.bin').read_bytes()),'cases':results,'checks':['A-D read/write/clear/readback','IDs 0 and 27 rejected for read/write','track 77 and drive 4 rejected','DMA FFF0, FF81, FFFF rejected for read/write','DMA FF80 accepted without wrap','page-zero and top-of-memory canaries preserved','multi-record bootstrap DMA and record span rejected before partial read','staged public read rejects wrapping DMA','missing and wrong-size A1 on A-D','read-only read succeeds and write returns A2 on A-D','failed staged reads preserve complete caller buffer','whole-image host comparison on every drive']}
 (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
