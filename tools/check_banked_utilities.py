#!/usr/bin/env python3
"""Run the packaged utilities on isolated, disposable cpmsim sets."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import md5, sha256
import json
import os
from pathlib import Path
import pty
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
import tty

import banked_disk_set as sets
from check_banked_commands import ROW
from check_banked_calls import ROOT, check

TEXT = b'Banked text test\r\n'.ljust(128,b'\x1a')
PROGRAM = b'        CSEG\r\n        LD C,9\r\n        LD DE,MSG\r\n        CALL 5\r\n        JP 0\r\nMSG:    DB "TEST PROGRAM$"\r\n        END\r\n\x1a'
PATCH = b'INPUT SAMPLE.TXT\r\nOUTPUT FIXED.TXT\r\n00: 42 61 -> 62 61\r\n\x1a'
ANSI = re.compile(rb'\x1b(?:\[[0-9;?]*[A-Za-z]|D)')


def run(kit, image, simulator, work):
    key = image.relative_to(kit/'factory')
    ansi = key.parts[0] == 'ansi'
    split = int(key.name,16)
    disks = work/'disks'
    receipt = json.loads((kit/'manifests'/key.with_suffix('.json')).read_text())
    sets.install(image, receipt, disks)
    shutil.copyfile(ROOT/'sdk/banked/diskdefs',work/'diskdefs')
    def cpm(drive, *args):
        subprocess.run(['cpmcp','-T','raw','-f','banked',disks/f'drive{drive}.dsk',*args],
                       cwd=work,check=True)
    for name, data in [('sample.txt',TEXT),('sample.mac',PROGRAM),('test.pat',PATCH)]:
        (work/name).write_bytes(data)
        cpm('h', name,'0:')
    master, slave = pty.openpty()
    tty.setraw(slave)
    steps = []
    def prompt(mark):
        b = mark.encode()+b'> '
        return ROW(b+b'_ ')+ROW(b) if ansi else b'\r'+b+b'_ \r'+b
    def send(keys, expect='', end='H0'):
        raw = keys if isinstance(keys,bytes) else (keys+'\r').encode()
        os.write(master,raw)
        suffix = prompt(end) if isinstance(end,str) else end
        output = bytearray()
        deadline = time.monotonic()+15
        while time.monotonic()<deadline and len(output)<500000:
            if select.select([master],[],[],.05)[0]:
                output.extend(os.read(master,16384))
                if suffix and output.endswith(suffix):
                    break
            elif output and not suffix:
                break
        clean = ANSI.sub(b'',output).decode('ascii','replace')
        if not output.endswith(suffix) or expect.lower() not in clean.lower():
            raise ValueError(f'{key} {keys!r} wanted {expect!r} / {end!r}: {clean[-400:]!r}')
        steps.append(str(keys))
        return clean

    proc = subprocess.Popen([simulator,'-z','-m','00','-d','disks'],cwd=work,
                            stdin=slave,stdout=slave,stderr=slave)
    try:
        send(b'',end=b'Enter: boot\r\n')
        send(b'\r','E: utilities','B31')
        for cmd, expect in [('path','G0:'),('ver','1.0.1'),('cpx list','F800h'),
                            ('cpx load rcp','unavailable'),('cpx unload rcp','unavailable'),('rsx /l','NDR'),
                            ('stat log','Checks passed'), ('config /media','MMF017@15+80'),
                            ('config /show','800 KiB'),('mount /l','drivep.dsk +80 tracks'),
                            ('mount /u a:','No live replacement'),('stat p: dsk:','00332'),
                            ('dup /copy h: b:','Refused'),('dup /copy h: d:','Refused'),
                            ('dup /check d:','All tracks checked'), ('dup /check c:','All tracks checked')]:
            send(cmd,expect,'B31')
        send('config /save b=3','Invalid map','B31')
        send('ndr /load b0:work.ndr','set loaded','B31')
        send('ndr','LAB','B31')
        reply = send('submit ask','From B1, user 31','B31')
        check('PRICE $5' in reply and 'Both lines returned' in reply,'batch input')
        after_boot = (disks/'driveb.dsk').read_bytes()
        send('dup /copy h: i:', 'confirm',b'')
        send(b'N','Cancelled','B31')
        check((disks/'drivei.dsk').read_bytes()==(image/'drivei.dsk').read_bytes(),'cancel changed disk')
        send('dup /copy h: i:', 'confirm',b'')
        send(b'Y','All tracks checked','B31')
        check((disks/'drivei.dsk').read_bytes()==(disks/'driveh.dsk').read_bytes(),'copy mismatch')
        send('dup /format i:', 'confirm',b'')
        send(b'Y','All tracks checked','B31')
        check((disks/'drivei.dsk').read_bytes()==(image/'drivei.dsk').read_bytes(),'format mismatch')
        send('h0:')
        send('stat mem',f'{64+2*(split//1024)} KiB physical RAM')
        send('time /provider','RTC80')
        send('time /set 01 00 12 00 00','Cannot set')
        send('pip p0:high.txt=h0:sample.txt')
        send('type p0:high.txt','Banked text test')
        today = date.today().isoformat()
        clock = send('time')
        check(today in clock or date.today().isoformat() in clock,clock)
        send('pip abc.txt=sample.txt')
        send('type abc.txt','Banked text test')
        send('ren def.txt=abc.txt','1 FILES RENAMED')
        send('copy sample.txt p: /v','P0:SAMPLE.TXT')
        send('era def.txt','Erase?',b'')
        send(b'Y','1 FILES ERASED')
        send('search "BANKED" sample.txt /nocase /nohex','Files matched: 1')
        send('crcksum sample.txt','CRC32')
        send('md5sum sample.txt',md5(TEXT).hexdigest())
        send('dump sample.txt','42 61 6E 6B')
        send('patch test.pat','full verification passed')
        send('w sample.txt output.txt','written to host')
        send('r output.txt again.txt','written to CP/M')
        send('type again.txt','Banked text test')
        for cmd, ext, left, right in [('cr','tzt','i','l'),('lzh','tyt','j','m'),('sq','tqt','k','n')]:
            send(f'{cmd} sample.txt {left}:','complete.')
            send(f'{"usq" if cmd=="sq" else "un"+cmd} {left}:sample.{ext} {right}:','complete.')
            send(f'compare sample.txt {right}:sample.txt','FILES IDENTICAL')
        send('f:',end='F0')
        send('noah /add h:demo.lbr h:sample.txt','1 file added','F0')
        send('noah /test h:demo.lbr','CRC OK','F0')
        send('h:')
        send('help pip','File and device transfer',b'')
        send(b'Q')
        send('help config','Active drives and saved maps',b'')
        send(b'Q')
        send('fdb g:disk.fdb','Entries: 108',b'')
        send('q')
        send('ed sample.txt','*',b'')
        send('a','*',b'')
        send('b#t','Banked text test',b'')
        send('q','Y/N',b'')
        send(b'Y')
        send('zsm4 sample=sample','Errors: 0')
        send('link sample[a]','CODE SIZE')
        send('sample','TEST PROGRAM')
        send('dlink second sample','report captured')
        send('dsym second.log','complete.')
        send('dasm sample.com','ZILOG',b'')
        send('d100,110','0E09',b'')
        send('g')
        send('ddt sample.txt','0180 0100',b'')
        send('d100,10f','42 61',b'')
        send('g0')
        for cmd in ('admtst','ansitst','vt52tst'):
            send(cmd,'center')
        send('ted sample.txt','TED>',b'')
        send('s','Banked text test',b'')
        send(b'Z','Zanked',b'')
        send(b'\x0bX','replace?',b'')
        send(b'Y')
        send('type sample.txt','Zanked text test')
        send('dir','SAMPLE')
        send('big','62 KiB COM passed')
        send('bye /y','System halted',b'')
        check(proc.wait(timeout=5)==0,'halt')
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        os.close(master)
        os.close(slave)
    check((disks/'driveb.dsk').read_bytes()==after_boot,'B changed after startup')
    for name in 'acdefg':
        check((disks/f'drive{name}.dsk').read_bytes()==(image/f'drive{name}.dsk').read_bytes(),name)
    for drive in 'lmnp':
        cpm(drive,'0:sample.txt',drive+'.out')
        check((work/(drive+'.out')).read_bytes()==TEXT,drive)
    cpm('h','0:fixed.txt','fixed.out')
    check((work/'fixed.out').read_bytes()==b'b'+TEXT[1:],'PATCH content')
    return dict(profile=str(key),steps=len(steps),script=sha256(json.dumps(steps).encode()).hexdigest(),
                manifest=sha256(json.dumps(receipt,sort_keys=True).encode()).hexdigest())


if __name__ == '__main__':
    kit, sim = (Path(v).resolve() for v in sys.argv[1:3])
    def trial(path):
        with tempfile.TemporaryDirectory() as tmp:
            return run(kit,path,sim,Path(tmp))
    cases = sorted((kit/'factory').glob(sys.argv[3] if len(sys.argv)>3 else '*/*/*'))
    check(len(cases)==8 if len(sys.argv)==3 else bool(cases),'profile count')
    with ThreadPoolExecutor(max_workers=4) as pool:
        print(json.dumps(list(pool.map(trial,cases)),indent=2))
