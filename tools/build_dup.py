#!/usr/bin/env python3
"""Build DUP alone using the same expanded source as native qualification."""
import argparse,hashlib
from pathlib import Path
from build_ccp import assemble
from build_disk_utilities import builtin_source
from system_layout import expand_layout
ROOT=Path(__file__).resolve().parents[1]

def expanded_source():
 text=expand_layout((ROOT/'src/utilities/dup.mac').read_text())
 text=text.replace('        INCLUDE dup-cli.inc',(ROOT/'src/utilities/dup-cli.inc').read_text())
 for name in ('common','fdbread'):
  text=text.replace('        INCLUDE disk/'+name+'.inc',(ROOT/'src/utilities/disk'/(name+'.inc')).read_text())
 text=text.replace('        INCLUDE disk/builtins.inc',builtin_source())
 text=text.replace('; @monitor-console@',(ROOT/'src/utilities/common/monitorconsole.inc').read_text())
 from system_layout import CONTEXT
 # Eight-inch Altair/Cromemco SD runs 250 kbit/s at 360 RPM. Keep the established
 # budgets byte-identical on other targets.
 eight_inch=bool(CONTEXT and CONTEXT[0]['target'] in ('altair','cromemco','imsai'))
 text=('DUP_FMCAP EQU '+str(5208 if eight_inch else 3125)+'\n'+
       'DUP_MFMCAP EQU '+str(10416 if eight_inch else 6250)+'\n'+text)
 if CONTEXT and CONTEXT[0]['target']=='trs80m2':
  text=text.replace('; @dup-boot-record-count@', '        LD A,(DCYL)\n        OR A\n        JR NZ,M2_TPDATA\n        LD HL,26\nM2_TPDATA:')
  text=text.replace('; @dup-boot-size@', '        LD A,(DCYL)\n        OR A\n        JR NZ,M2_GSDATA\n        LD (SSIZE),A\n        RET\nM2_GSDATA:')
  text=text.replace('; @dup-boot-sector-id@', '        LD A,(DCYL)\n        OR A\n        JR NZ,M2_IDDATA\n        LD A,(DSEC)\n        INC A\n        LD B,A\n        JR WIDOUT\nM2_IDDATA:')
 from shared_ui import expand_dup_ui
 return expand_dup_ui(text)

def main():
 p=argparse.ArgumentParser();p.add_argument('--assembler',type=Path,default=Path.home()/'bin/z80asm');a=p.parse_args()
 out=ROOT/'build/utilities';out.mkdir(parents=True,exist_ok=True)
 data=assemble(a.assembler,expanded_source(),out/'DUP.COM',out/'dup.lst',256)
 assert len(data)<=0x3d00,'DUP overlaps private stack'
 print(hashlib.sha256(data).hexdigest(),f'DUP: {len(data)} bytes')
if __name__=='__main__':main()
