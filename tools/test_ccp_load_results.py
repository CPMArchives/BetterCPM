#!/usr/bin/env python3
"""Execute the assembled CCP with declared BDOS EOF/error result providers."""
from pathlib import Path
import re
from build_ccp import assemble
from test_ccp import cpu,symbol,BASE,call
from system_layout import LAYOUT
R=Path(__file__).resolve().parents[1];W=R/'build/compatibility/loader-results';W.mkdir(parents=True,exist_ok=True)
source='''        ORG %d
        LD A,C
        CP 25
        JR Z,DRIVE
        CP 32
        JR Z,USER
        CP 26
        JR Z,DMA
        CP 15
        JR Z,OPEN
        CP 20
        JR Z,READ
        XOR A
        RET
OPEN:   LD HL,0F109H
        INC (HL)
        LD A,(0F108H)
        OR A
        JR Z,FOUND
        LD A,(HL)
        CP 1
        JR NZ,FOUND
        LD A,0FFH
        RET
FOUND:  LD HL,15
        ADD HL,DE
        LD (HL),1
        XOR A
        RET
DRIVE:  LD A,3
        RET
USER:   LD A,E
        CP 0FFH
        LD A,(0F10AH)
        RET Z
        LD A,E
        LD (0F106H),A
        LD (0F10AH),A
        RET
DMA:    LD (0F100H),DE
        XOR A
        RET
READ:   LD A,(0F108H)
        OR A
        LD A,(0F10AH)
        JR NZ,READZERO
        CP 7
        JR READCHECK
READZERO: OR A
READCHECK: JR Z,READOK
        LD A,1
        LD (0F10BH),A
READOK: LD HL,0F102H
        INC (HL)
        LD A,(HL)
        CP 1
        JR NZ,FINAL
        LD HL,PROGRAM
        LD DE,(0F100H)
        LD BC,128
        LDIR
        XOR A
        RET
FINAL:  LD A,(0F103H)
        RET
PROGRAM: DB 03EH,1,032H,4,0F1H,0C3H,0FFH,0FFH
        DS 120
        END
'''%LAYOUT['BDOS']
stub=assemble(Path('/Users/nathanael/bin/z80asm'),source,W/'provider.bin',W/'provider.lst',LAYOUT['BDOS'])
# Use the assembled reader's status address, which moved with the PATH layout.
listing=(R/'build/system/extensions.lst').read_text(encoding='latin-1')
status_hex,=re.findall(r'^([\da-f]{4})\s+=.*?\bLY_LERR\s+EQU\b',listing,re.M|re.I)
status_address=int(status_hex,16)
for fallback in (0,1):
 for result in (1,2,0xFF,0):
  m=cpu();m.sp=0xF300;m.mem[0xF108]=fallback;m.mem[0xF10A]=7;m.mem[4]=0xAF
  for key,name in [('SYSTEM','gateway'),('EXTENSIONS','extensions')]:
   data=(R/f'build/system/{name}.bin').read_bytes();base=LAYOUT[key];m.mem[base:base+len(data)]=data
  m.mem[0:3]=bytes([0xc3,0xff,0xff])  # record warm-boot handoff without rebuilding
  m.setword(LAYOUT['SYSTEM']+0x90,0x9000)
  m.mem[LAYOUT['BDOS']:LAYOUT['BDOS']+len(stub)]=stub
  m.mem[5:8]=bytes((0xC3,LAYOUT['BDOS']&0xFF,LAYOUT['BDOS']>>8))
  m.setword(LAYOUT['SYSTEM']+0x8c,BASE)
  head,shutdown=0x8000,0x8010
  m.mem[head:head+8]=bytes(6)+shutdown.to_bytes(2,'little')
  callback=bytes((0x3A,0x0A,0xF1,0xFE,7,0x28,5,0x3E,1,0x32,0x0C,0xF1,0x21,7,0xF1,0x34,0xC9))
  m.mem[shutdown:shutdown+len(callback)]=callback
  m.setword(LAYOUT['SYSTEM']+0x86,head)
  # The prompt snapshots D7 before dispatch. Loading must preserve the packed DU.
  call(m,symbol('CCP_SNAPSHOT'))
  assert m.mem[4]==0x73 and m.mem[0x4d:0x50]==bytes((3,7,1))
  command=b'probe One.txt tWo.Dat';m.mem[symbol('CCP_COUNT')]=len(command);start=symbol('CCP_DATA');m.mem[start:start+len(command)]=command
  call(m,symbol('CCP_UPPER'))
  m.mem[0x5c:0x80]=bytes([0xa5])*36;m.mem[0xF103]=result
  address=symbol('CCP_LOAD');m.mem[0xF200:0xF204]=bytes([0xCD,address&255,address>>8,0xC9])
  try:
   m.run(0xF200,limit=1000000)
  except AssertionError as error:
   stack=bytes(m.mem[m.sp:m.sp+12]).hex()
   raise AssertionError(f'COM probe stopped at {m.pc:04X}h SP={m.sp:04X}h head={m.word(LAYOUT["SYSTEM"]+0x86):04X} shutdown={m.mem[0xF107]:02X} stack={stack}') from error
  assert m.mem[0xF10C]==0, 'CPX shutdown observed lookup user rather than caller user'
  assert m.mem[0xF10B]==0, 'sequential reader used caller user instead of lookup user'
  assert m.mem[0xF106]==7,'caller user was not restored'
  assert m.mem[0xF107]==1 and m.word(LAYOUT['SYSTEM']+0x86)==0,'COM handoff did not shut down the CPX chain exactly once'
  assert m.mem[4]==0x73, 'loader changed packed page-zero caller DU'
  status=m.mem[status_address]
  assert status=={1:0, 2:1, 0xFF:0xFE, 0:0xFF}[result], 'CCP reentry diagnostic class'
  if result==1:
   assert m.mem[0x48]==0, 'successful loader left abort recovery armed'
   assert m.mem[0xF104]==1,'EOF did not execute the complete image'
   assert m.mem[0x5d:0x65]==b'ONE     ' and m.mem[0x6d:0x75]==b'TWO     '
   assert m.mem[0x80:0x92]==bytes([16])+b' ONE.TXT TWO.DAT'+bytes([0])
  else:
   assert m.mem[0xF104]==0,f'failed load executed at status {result:02X}'
   assert m.pc==0xffff,'failed load did not enter warm boot'
  assert m.mem[0xF109]==1+fallback,'unexpected lookup retry after read failure'
  print(f'fallback={fallback} EOF/error provider {result:02X}: execution and preparation boundary passed')
print('Successful EOF, logical read failure, final BIOS-error return, and oversize rejection passed')
