#!/usr/bin/env python3
"""Probe exact-name Delete and Rename on disposable cpmsim media.

Use a Standard system disk with --diskdefs or a Banked HD512 factory disk
without it. Requires z80asm, cpmtools and pexpect. Never run CE.COM on
live disks. It creates and deletes scratch files.
"""
import argparse
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import subprocess

# DIRTEST 0370 and 0371 require an external observer of non-return.
cases = dict(S='READY', D='File R/O', R='File R/O', W='REFUSED',
             X='REFUSED', M='REFUSED', N='REFUSED', T='REFUSED',
             P='Disk R/O', V='INTACT', C='CLEAN')

def make(asm, out, drive=1):
    code = ['ASEG','ORG 100H','LD SP,4000H','LD A,(82H)']
    emit = code.extend
    def call(fn, f='SRC', expected=0):
        emit(['LD DE,'+f,'LD C,'+str(fn),'CALL 5'])
        if expected is None:
            emit(['JP BAD'])
        elif expected == 'slot':
            emit(['CP 4','JP NC,BAD'])
        else:
            emit(['CP '+str(expected),'JP NZ,BAD'])
    def done(msg):
        emit(['LD DE,MSG'+msg,'JP PRINT'])
    for op in cases:
        emit([f"CP '{op}'",'JP Z,DO'+op])
    emit(['JP BAD','DOS: LD DE,BUFFER','LD C,26','CALL 5'])
    for f in ('CREATE','GUARD'):
        call(22,f,'slot')
        call(21,f)
        call(16,f,'slot')
    emit(['LD A,0C4H','LD (SRC+9),A'])
    call(30,'SRC','slot')
    done('READY')
    for op,fn in [('D',19),('R',23),('W',19),('X',23),('M',19),('N',23),('T',23),('P',19)]:
        emit(['DO'+op+': NOP'])
        if op in 'WX':
            emit(["LD A,'?'","LD (SRC+7),A"])
        if op in 'MN':
            emit(["LD A,'Z'","LD (SRC+1),A"])
        if op=='T':
            emit(['LD HL,GUARD','LD DE,SRC+16','LD BC,12','LDIR'])
        if op=='P':
            emit([f'LD E,{drive-1}','LD C,14','CALL 5','LD C,28','CALL 5'])
        call(fn,expected=None if op in 'DRP' else 255)
        done('REFUSED')
    emit(['DOV: LD DE,BUFFER','LD C,26','CALL 5'])
    for f in ('CREATE','GUARD'):
        call(15,f,'slot')
        if f=='CREATE':
            emit(['LD A,(CREATE+9)','AND 80H','JP Z,BAD'])
        emit(['XOR A','LD (BUFFER),A'])
        call(20,f)
        emit(['LD A,(BUFFER)','CP 65','JP NZ,BAD'])
    call(15,'DEST',255)
    done('INTACT')
    emit(['DOC: NOP'])
    call(30,'CREATE','slot')
    call(23)
    call(19,'DEST')
    call(15,'CREATE',255)
    call(15,'DEST',255)
    call(15,'GUARD','slot')
    done('CLEAN')
    emit(['BAD: LD DE,FAILED','PRINT: LD C,9','CALL 5','JP 0',
          "FAILED: DB 'PROBE-FAIL',13,10,'$'"])
    for msg in ('READY','REFUSED','INTACT','CLEAN'):
        emit([f"MSG{msg}: DB 'PROBE-{msg}',13,10,'$'"])
    emit([f"SRC: DB {drive},'ROTEST1 DAT',0,0,0,0",
          f"DB {drive},'RODEST  DAT'",'DS 8,0'])
    for f,name in [('CREATE','ROTEST1 DAT'),('GUARD','ROGUARD DAT'),('DEST','RODEST  DAT')]:
        emit([f"{f}: DB {drive},'{name}'",'DS 24,0'])
    emit(['BUFFER: DS 128,65','END'])
    source = out.with_suffix('.mac')
    source.write_text('\n'.join(s if ':' in s else '        '+s for s in code)+'\n')
    subprocess.run([asm,'-fb','-o'+str(out),source],check=True)

def verify(op, text):
    expected = cases[op]
    markers = [m for m in ('File R/O','Disk R/O','PROBE-FAIL','PROBE-READY',
                            'PROBE-REFUSED','PROBE-INTACT','PROBE-CLEAN') if m in text]
    if markers != [expected if '/' in expected else 'PROBE-'+expected]:
        raise AssertionError((op, text))

def exercise(sim, system, diskdefs, assembler):
    import pexpect
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        disks = work/'disks'
        (disks/'images').mkdir(parents=True)
        boot = disks/'drivea.dsk'
        shutil.copyfile(system, boot)
        program = work/'probe.com'
        make(assembler, program, 2 if diskdefs else 1)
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
            for op in cases:
                child.send(('B:' if diskdefs else '')+'CE '+op+'\r')
                child.expect(prompt)
                verify(op, child.before)
                if op=='S':
                    baseline = target.read_bytes()
                elif op!='C' and target.read_bytes()!=baseline:
                    raise AssertionError('disk changed during '+op)
                print('PASS',op,cases[op])
        finally:
            child.close(force=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('sim','system','--diskdefs'):
        parser.add_argument(name,type=lambda s:Path(s).resolve())
    parser.add_argument('--assembler',default='z80asm')
    exercise(**vars(parser.parse_args()))
