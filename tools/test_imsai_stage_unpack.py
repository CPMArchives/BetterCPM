#!/usr/bin/env python3
"""Execute the emitted checked stage decoder with positive and bounded faults."""
import argparse, hashlib, json
from pathlib import Path
from test_bios import Z80
from build_z80pack_image import symbols

def sha(b): return hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--image-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 src=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
 stages=src/'command-loader';inner=(stages/'stage2.bin').read_bytes();runtime=(stages/'stage2-runtime.bin').read_bytes();packed=(stages/'stage2-packed.bin').read_bytes();sy=symbols(stages/'stage2-runtime.lst');bios=symbols(src/'bios.lst')['BIOS'];cases=[]
 cpu=Z80(b'');cpu.sp=0x2f00;cpu.mem[0x500:0x500+len(packed)]=packed
 # Stop only after the decoded inner entry calls its first BIOS service.
 from test_bios import SENTINEL
 cpu.mem[bios+66:bios+69]=bytes((0xc3,SENTINEL&255,SENTINEL>>8))
 cpu.mem[0xe00:0xff0]=bytes([0xa5])*0x1f0
 cpu.run(0x500,limit=200000)
 assert bytes(cpu.mem[0x500:0x500+len(inner)])==inner
 assert bytes(cpu.mem[0xe00:0xff0])==bytes([0xa5])*0x1f0
 cases.append({'case':'emitted wrapper and complete decode','status':'PASS','decoded_sha256':sha(inner),'stack_guard_unchanged':True})
 for name in ('backreference-before-output','truncated-input'):
  cpu=Z80(b'');cpu.sp=0x2f00;cpu.mem[0x3000:0x3000+len(runtime)]=runtime;cpu.mem[0x500:0xe00]=bytes([0xa5])*0x900
  if name=='backreference-before-output':cpu.mem[sy['PDATA']:sy['PDATA']+2]=bytes((0,0))
  else:
   at=sy['PSOURCE'];cpu.mem[at:at+2]=sy['PEND'].to_bytes(2,'little')
  try:cpu.run(0x3000,limit=200000);raise AssertionError('malformed decoder input returned')
  except (AssertionError,NotImplementedError) as exc:
   assert cpu.pc in (sy['PFAIL'],sy['PFAIL']+1),(name,hex(cpu.pc),str(exc))
  assert bytes(cpu.mem[0x500:0xe00])==bytes([0xa5])*0x900
  cases.append({'case':name,'status':'PASS','halted_before_output':True})
 result={'status':'PASS','scope':'Unmodified emitted Z80 wrapper/runtime under instruction harness; complete decode and two explicit malformed-stream providers. ROM boot and authenticated carrier corruption are separate real-simulator gates.','inner_sha256':sha(inner),'runtime_sha256':sha(runtime),'wrapper_sha256':sha(packed),'cases':cases}
 (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print('PASS: checked stage decode and bounded rejection')
if __name__=='__main__':main()
