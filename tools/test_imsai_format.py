#!/usr/bin/env python3
"""Verify ABI-5 stream data, rejection before writes and alias protection."""
import argparse,hashlib,json,os,shutil
from pathlib import Path
from test_imsai_system import Terminal

def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--image-dir',type=Path,required=True);p.add_argument('--simulator',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 image=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False);shutil.copytree(image/'disks',out/'disks');shutil.copy2(image/'system.conf',out/'system.conf')
 before={x:(out/f'disks/drive{x}.dsk').read_bytes() for x in 'abcd'}
 t=Terminal(a.simulator.resolve(),out)
 try:
  t.prompt();t.cursor=len(t.data);os.write(t.master,b'IFORM\r');t.expect('BAD FORMAT ATOMIC PASS')
  for x in 'abcd':
   if (out/f'disks/drive{x}.dsk').read_bytes()!=before[x]:raise AssertionError('invalid format request changed '+x)
  os.write(t.master,b'!');t.expect('IMSAI FORMAT STREAM PASS');t.prompt()
  t.cursor=len(t.data);os.write(t.master,b'DUP /FORMAT B:\r');t.expect(r'Format this disk\? \[Y/N\] ');os.write(t.master,b'Y');t.expect('Format complete.',timeout=90);t.prompt();t.cursor=len(t.data);os.write(t.master,b'BYE\r');t.expect('System halted');t.process.wait(timeout=5)
  if t.process.returncode:raise AssertionError('simulator exit')
 finally:t.close()
 if b'FORMAT STREAM FAIL' in t.data or b'CPX?' in t.data:raise AssertionError('guest reported failure')
 records=[]
 for x in 'abcd':
  expected=bytearray(before[x])
  if x=='b':expected=bytearray([0xE5])*256256
  if x=='c':
   for sector in range(1,27):
    at=(70*26+sector-1)*128;expected[at:at+128]=bytes([0x80+sector])*128
  actual=(out/f'disks/drive{x}.dsk').read_bytes()
  if actual!=expected:raise AssertionError('format wrote unexpected bytes on '+x)
  records.append({'physical_drive':x.upper(),'before_sha256':sha(before[x]),'after_sha256':sha(actual),'expected_sha256':sha(expected),'whole_image_matches':True})
 (out/'result.json').write_text(json.dumps({'status':'PASS','scope':'ABI-5 formatting through logical-to-physical binding','command':t.command,'simulator_sha256':sha(a.simulator.read_bytes()),'candidate_sha256':sha((image/'candidate.json').read_bytes()),'transcript_sha256':sha(t.data),'images':records,'checks':['invalid final sector leaves all 26 sectors unwritten','physical A protected through logical B alias','unsupported side rejected','stream DMA wrap rejected','all 26 payloads preserved from reverse-order sector headers (not replaced with E5)','exact target cylinder and assigned physical drive','whole-image comparisons on A-D','shared DUP formats and verifies all 77 tracks using its real FM stream']},indent=2)+'\n');print('PASS: atomic stream validation, alias protection and exact payload writes')
if __name__=='__main__':main()
