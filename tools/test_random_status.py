#!/usr/bin/env python3
"""Run a CP/M storage probe on disposable cpmsim images.

Requires z80asm, cpmtools and pexpect. Supply the native simulator and
boot disk. Pass --diskdefs with the Standard system disk definition file.
Omit it for a Banked HD512 factory image. The source images stay untouched.
"""
import argparse
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import subprocess

def make(asm, out, drive=1, stale_fn=34, pause=False):
    body=['ASEG','ORG 100H','LD SP,4000H','LD DE,BUF','LD C,26','CALL 5']
    results=[]
    def emit(*lines):body.extend(lines)
    def record(name):
        emit('LD (RESULTS+'+str(len(results))+'),A')
        results.append(name)
    def call(fn,name,f='LIVE',rr=None):
        if rr is not None:
            emit(f'LD HL,{rr%65536}',f'LD ({f}+33),HL',f'LD A,{rr>>16}',f'LD ({f}+35),A')
        emit('LD DE,'+f,'LD C,'+str(fn),'CALL 5')
        record(name)
    # Leave a whole block missing below EOF on both CCS and HD512.
    call(22,'make')
    call(34,'write0',rr=0)
    call(40,'write74',rr=74)
    call(16,'close')
    call(15,'open','FO')
    emit('LD A,90','LD (BUF),A')
    call(33,'hole','FO',40)
    emit('LD A,(BUF)');record('untouched')
    call(20,'seqhole','FO')
    call(33,'range','FO',65536)
    call(33,'zero','FO',0)
    emit('LD A,(BUF)');record('data0')
    emit('LD A,90','LD (BUF),A')
    # Reuse the FCB so an old map paired with the new EX cannot hide.
    call(33,'missing','FO',512)
    call(33,'retry','FO',512)
    emit('LD A,(BUF)');record('postretry')
    emit('LD A,(FO+12)');record('oldex')
    emit('LD A,(FO+14)');record('olds2')
    emit('LD A,(FO+32)');record('oldcr')
    call(15,'fresh','FRESH')
    call(33,'last','FRESH',74)
    emit('LD A,(BUF)');record('data74')
    emit('LD HL,65535','LD (FRESH+16),HL','LD A,90','LD (BUF),A')
    call(33,'invalid','FRESH',0)
    emit('LD A,(BUF)');record('afterinvalid')
    # Force logical Close to miss by deleting through a second FCB.
    call(22,'dirty','DIRTY')
    call(21,'sequential','DIRTY')
    call(19,'remove','DEL')
    # Pause only in the host-driven test. The standalone ROM probe
    # records the same statuses without requiring console input.
    if pause:
        emit('LD DE,PAUSE','LD C,9','CALL 5','LD C,1','CALL 5')
    call(stale_fn,'switch','DIRTY',512)
    call(stale_fn,'switch_retry','DIRTY',512)
    for offset, name in [(14,'dirty_s2'), (15,'dirty_rc'), (32,'dirty_cr')]:
        emit(f'LD A,(DIRTY+{offset})')
        record(name)
    call(16,'stale_close','DIRTY')
    emit('LD A,(DIRTY+12)');record('ex')
    call(15,'checknew','AFTER')
    emit('LD A,128','LD (DIRTY+32),A')
    call(21,'rollover','DIRTY')
    emit('LD A,(DIRTY+12)');record('afterrollover')
    emit('LD A,(DIRTY+32)');record('boundary')
    emit('LD DE,TITLE','LD C,9','CALL 5')
    for i in range(len(results)):
        emit(f'LD A,(RESULTS+{i})','CALL HEXOUT')
    emit('LD DE,FIN','LD C,9','CALL 5','JP 0','HEXOUT: PUSH AF','RRCA','RRCA','RRCA','RRCA','CALL DIG','POP AF','DIG: AND 15','CP 10','JR C,SMALL','ADD A,7',"SMALL: ADD A,'0'",'LD E,A','LD C,2','JP 5',"TITLE: DB 'RESULT=','$'","FIN: DB '-END',13,10,'$'")
    for f in ('LIVE','FO','FRESH','DIRTY','DEL','AFTER'):
        name='CEHOLE  DAT' if f in ('LIVE','FO','FRESH') else 'CEDIRTY DAT'
        emit(f"{f}: DB {drive},'{name}'",'DS 24,0')
        if f=='AFTER':body[-1]='DB 4' + ',0'*23
    if pause:
        emit("PAUSE: DB 'DELETED-READY','$'")
    emit('BUF: DS 128,65', f'RESULTS: DS {len(results)},0', 'END')
    out.with_suffix('.mac').write_text('\n'.join(line if ':' in line else '        '+line for line in body)+'\n')
    subprocess.run([asm,'-fb','-o'+str(out),out.with_suffix('.mac')],check=True)
    return results


def check(values):
    expected = dict(write0=0, write74=0, hole=1, untouched=90, seqhole=1,
                    range=6, zero=0, data0=65, missing=4, retry=4, postretry=90,
                    oldex=0, olds2=128, oldcr=0, last=0, data74=65,
                    invalid=255, afterinvalid=90, sequential=0, switch=3, switch_retry=3,
                    dirty_s2=0, dirty_rc=1, dirty_cr=1, stale_close=255,
                    ex=0, checknew=255, rollover=255, afterrollover=0, boundary=128)
    for name, value in values.items():
        if name in ('make','close','open','fresh','dirty','remove'):
            if value not in range(4):
                raise AssertionError((name, value))
        elif expected.pop(name) != value:
            raise AssertionError((name, values))
    if expected:
        raise AssertionError(expected)


def exercise(sim, system, diskdefs, assembler, stale_fn):
    import pexpect
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        disks = work/'disks'
        (disks/'images').mkdir(parents=True)
        boot = disks/'drivea.dsk'
        shutil.copyfile(system, boot)
        program = work/'probe.com'
        fields = make(assembler, program, 2 if diskdefs else 1, stale_fn, pause=True)
        if diskdefs:
            shutil.copyfile(diskdefs, work/'diskdefs')
            fmt, target = 'bettercpm-default', disks/'driveb.dsk'
            target.write_bytes(bytes([229]) * (80 * 18 * 256))
            args = ['-z','-d',str(disks)]
        else:
            (work/'diskdefs').write_text(
                'diskdef hd512\n seclen 512\n tracks 1040\n sectrk 16\n'
                ' blocksize 4096\n maxdir 512\n skew 0\n boottrk 16\n os 2.2\nend\n')
            fmt, target, args = 'hd512', boot, []
        subprocess.run(['cpmcp','-T','raw','-f',fmt,target,program,'0:CE.COM'],
                       cwd=tmp,check=True)
        env = dict(os.environ, XDG_CONFIG_HOME=str(work/'config'),
                   PATH=str(sim.parent/'srctools')+':'+os.environ['PATH'])
        child = pexpect.spawn(str(sim), args, cwd=tmp, env=env, timeout=20,
                              encoding='latin1')
        prompt = r'\rA0(?: \[ROOT\])?> _ \rA0(?: \[ROOT\])?> '
        try:
            child.expect(prompt)
            child.send('B:CE\r' if diskdefs else 'CE\r')
            child.expect_exact('DELETED-READY')
            deleted = target.read_bytes()
            child.send('G')
            child.expect('RESULT=([0-9A-F]+)-END')
            values = dict(zip(fields, bytes.fromhex(child.match[1]), strict=True))
            child.expect(prompt)
            check(values)
            if target.read_bytes() != deleted:
                raise AssertionError(f'F{stale_fn} stale FCB changed the disk')
            print(f'PASS F{stale_fn} retry and unchanged disk', values)
        finally:
            child.close(force=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('sim','system','--diskdefs'):
        parser.add_argument(name,type=lambda s:Path(s).resolve())
    parser.add_argument('--assembler',default='z80asm')
    options = vars(parser.parse_args())
    for fn in (33, 34, 40):
        exercise(**options, stale_fn=fn)
