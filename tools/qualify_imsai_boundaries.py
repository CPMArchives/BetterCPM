#!/usr/bin/env python3
"""Run supplemental native console, device, BOOT/WBOOT and BDOS error witnesses.

Controlled-vector probes qualify BDOS boundaries, not physical peripherals.
All mutations occur on private media; the System master must remain identical.
"""
import argparse, hashlib, json, os, re, shutil
from pathlib import Path
from build_ccp import assemble
from imsai_media import image
from test_imsai_system import Terminal
ROOT=Path(__file__).resolve().parents[1]
ROUTES='''        ORG 100H
        LD DE,BEGIN
        LD C,9
        CALL 5
        XOR A
        LD (BYTE),A
LOOP:   LD A,(BYTE)
        LD (3),A
        LD C,65
        LD A,12
        CALL VECTOR
        LD C,76
        LD A,15
        CALL VECTOR
        LD C,80
        LD A,18
        CALL VECTOR
        LD A,21
        CALL VECTOR
        LD C,A
        LD A,(BYTE)
        AND 0CH
        LD A,C
        JR NZ,ABSENT
        CP 82
        JR NZ,FAIL
        JR RDRDONE
ABSENT: CP 26
        JR NZ,FAIL
RDRDONE: LD A,45
        CALL VECTOR
        LD C,A
        LD A,(BYTE)
        AND 0C0H
        CP 040H
        LD A,C
        JR NZ,NOTREADY
        CP 0FFH
        JR NZ,FAIL
        JR NEXT
NOTREADY: OR A
        JR NZ,FAIL
NEXT:   LD HL,BYTE
        INC (HL)
        JR NZ,LOOP
        LD A,095H
        LD (3),A
        LD DE,DONE
        LD C,9
        CALL 5
        JP 0
FAIL:   LD A,095H
        LD (3),A
        LD DE,BAD
        LD C,9
        CALL 5
        JP 0
VECTOR: LD HL,(1)
        DEC HL
        DEC HL
        DEC HL
        LD E,A
        LD D,0
        ADD HL,DE
        JP (HL)
BYTE: DB 0
BEGIN: DB 'ROUTE-BEGIN','$'
DONE: DB 'ROUTE-END PASS',13,10,'$'
BAD: DB 'ROUTE-FAIL',13,10,'$'
        END
'''
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--image-dir',type=Path,required=True);p.add_argument('--simulator',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 src=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
 master=(src/'disks/drivea.dsk').read_bytes();cases=[]
 def work(name):
  w=out/name;w.mkdir();shutil.copytree(src/'disks',w/'disks')
  for n in ('system.conf','diskdefs'):shutil.copy2(src/n,w/n)
  return w
 def fixture(w,n,s):return (n+'.COM',assemble(Path.home()/'bin/z80asm',s,w/(n+'.COM'),w/(n+'.lst'),0x100))
 def finish(t,w,name):
  t.close();assert (w/'disks/drivea.dsk').read_bytes()==master
  cases.append({'name':name,'status':'PASS','transcript_sha256':hashlib.sha256(t.data).hexdigest()})
 w=work('console');files=[fixture(w,'ROUTES',ROUTES)]
 parity='''        ORG 100H
        LD DE,READY
        LD C,9
        CALL 5
        LD A,091H
        LD (3),A
        LD HL,(1)
        LD DE,18
        ADD HL,DE
        CALL READER
        CP 052H
        LD DE,BAD
        JR NZ,SHOW
        LD DE,GOOD
SHOW:   LD A,095H
        LD (3),A
        LD C,9
        CALL 5
        RET
READER: JP (HL)
READY: DB 'READER PARITY READY',13,10,'$'
GOOD: DB 'READER PARITY PASS',13,10,'$'
BAD: DB 'READER PARITY FAIL',13,10,'$'
        END
'''
 files.append(fixture(w,'RPARITY',parity))
 for n,s in [('CHAR','morechar'),('BUFFER','bdos-manual-probes'),('BOOT','bootmore'),('KCASE','../model2/keycase')]:
  text=(ROOT/'tests/fixtures/conformance'/(s+'.mac')).read_text()
  if n=='BOOT':
   # The shared reconstruction owns transient scratch; do not assume a RAM
   # sentinel survives. Observe the reconstructed gateways and drive natively.
   text='''        ORG 100H
        LD A,(82H)
        CP 'V'
        JR Z,VERIFY
        LD (MODE),A
        LD E,1
        LD C,14
        CALL 5
        LD DE,6000H
        LD C,26
        CALL 5
        LD HL,(1)
        XOR A
        LD (0),A
        LD (5),A
        LD A,(MODE)
        CP 'C'
        JR NZ,ENTER
        DEC HL
        DEC HL
        DEC HL
ENTER:  JP (HL)
VERIFY: LD A,(0)
        CP 0C3H
        JR NZ,BAD
        LD A,(5)
        CP 0C3H
        JR NZ,BAD
        LD C,12
        CALL 5
        CP 022H
        JR NZ,BAD
        LD C,25
        CALL 5
        LD B,A
        LD A,(84H)
        SUB '0'
        CP B
        JR NZ,BAD
        LD DE,GOOD
        JR SHOW
BAD:    LD DE,FAIL
SHOW:   LD C,9
        CALL 5
        JP 0
MODE: DB 0
GOOD: DB 'BOOT GATEWAYS VERSION DRIVE PASS',13,10,'$'
FAIL: DB 'BOOT STATE FAIL',13,10,'$'
        END
'''
  if n=='KCASE':text=text.replace("DB ' AbcD'","DB ' ABCD'").replace('EDITED MIXED CASE','EDITED UPPERCASE TAIL')
  files.append(fixture(w,n,text))
 files.append(('BTONE.DAT',b'boot witness'.ljust(128,b'\x1a')))
 (w/'disks/driveb.dsk').write_bytes(image(bytes(20480),files))
 # Cold BOOT returns A; warm BOOT preserves B. Both rebuild damaged gateways.
 t=Terminal(a.simulator.resolve(),w)
 try:
  t.prompt();t.cursor=len(t.data);t.type_command('B:ROUTES');t.expect('ROUTE-BEGIN');__import__('time').sleep(.08);os.write(t.master,b'R'*64);t.expect('ROUTE-END PASS');t.prompt()
  block=bytes(t.data).split(b'ROUTE-BEGIN',1)[1].split(b'ROUTE-END',1)[0]
  expected=b''.join((b'A' if (v&3)==1 or ((v&3)==2 and v>>6==1) else b'')+(b'L' if v>>6==1 else b'') for v in range(256))
  assert block==expected,(len(block),len(expected))
  t.cursor=len(t.data);t.type_command('B:RPARITY');t.expect('READER PARITY READY');__import__('time').sleep(.08);os.write(t.master,bytes([0xd2]));t.expect('READER PARITY PASS');t.prompt()
  t.send('B:CHAR');assert len(re.findall(rb'\d{4} P R Controlled logical-device boundary passed',t.data))==7 and b' F R ' not in t.data
  t.cursor=len(t.data);t.type_command('B:BUFFER');t.expect('0420 INPUT READY')
  for c in b'BUFFER42\r':os.write(t.master,bytes([c]));__import__('time').sleep(.02)
  t.expect('OR-0519 PASS');t.prompt()
  os.write(t.master,b'CANCEL\x03');t.prompt();t.send('B:KCASE AbX\x08cD','EDITED UPPERCASE TAIL PASS')
  for mode,drive,card in [('C','A','0593'),('W','B','0595')]:
   if mode=='W':t.send('B:',drive='B')
   t.cursor=len(t.data);t.type_command('B:BOOT '+mode);t.prompt(drive)
   t.send('PATH B0:',drive=drive)
   t.send('BOOT V '+('0' if drive=='A' else '1'),'BOOT GATEWAYS VERSION DRIVE PASS',drive=drive)
  t.send('A:',drive='A');t.send('STAT MEM','Maximum loadable COM: 57344 bytes')
 finally:finish(t,w,'256 native routes; zero-parity READER D2->52; controlled device dispatch; input editing; separate line/DMA; BOOT/WBOOT')
 for action in ('suspended','ignore','abort'):
  w=work('fault-'+action);code=(ROOT/'tests/fixtures/conformance/faultmore.mac').read_text()
  files=[fixture(w,'FAULT',code),('BTONE.DAT',b'HEALTHY READ AFTER ABORT\r\n\x1a')]
  (w/'disks/driveb.dsk').write_bytes(image(bytes(20480),files));before=(w/'disks/driveb.dsk').read_bytes()
  t=Terminal(a.simulator.resolve(),w)
  try:
   t.prompt();t.send('B:',drive='B');t.cursor=len(t.data);t.type_command('FAULT');t.expect('Bad Sector')
   if action=='suspended':
    try:t.expect('READ CALLER RESUMED',timeout=1);raise AssertionError('caller resumed without decision')
    except AssertionError as e:
     assert 'timeout waiting' in str(e)
   elif action=='ignore':
    os.write(t.master,b'I');t.expect('READ CALLER RESUMED');t.expect('Bad Sector');os.write(t.master,b'I');t.expect('FAULT PROVIDER COMPLETED BOTH CALLS');t.prompt('B')
   else:
    os.write(t.master,b'\x03');t.prompt('B');t.send('TYPE BTONE.DAT','HEALTHY READ AFTER ABORT',drive='B');assert b'READ CALLER RESUMED' not in t.data
   assert (w/'disks/driveb.dsk').read_bytes()==before
  finally:finish(t,w,'BDOS physical-error '+action)
 (out/'result.json').write_text(json.dumps({'status':'PASS','system_sha256':hashlib.sha256(master).hexdigest(),'cases':cases,'scope':'Native real simulator, with explicit controlled BIOS providers for logical-device and final-BDOS-error boundaries; physical FIF faults covered separately.'},indent=2)+'\n')
 print('PASS: native console, device, boot and error boundaries')
if __name__=='__main__':main()
