#!/usr/bin/env python3
"""Exercise the external SIG/M 28 address database against a CP/M 2.2 control."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from check_banked_calls import ROOT, check, digest
from check_banked_modules import expected_profiles
from check_banked_commands import ROW, prompt
from check_banked_recovery_console import HINT
from test_z80pack_sysgen_install import session


def exercise(args, disks, key, name, stop=False):
    stock = key == 'stock'
    ansi = key.startswith('ansi')
    ready = b'B>' if stock else (ROW(b'B31> _ ')+ROW(b'B31> ') if ansi else prompt())
    commands = [(b'B:\r' if stock else b'\r', ready, 5)]

    def enter(value, plain, styled=None):
        commands.append((value+b'\r', styled if ansi else plain, 4))

    # NAD uses legacy terminal coordinates. Synchronize on the actual
    # monitor output, including the cursor positions emitted by ANSI.
    enter(b'NAD', b'OR  SPACES\r\n\r\n', ROW(b'        EXTENSION MUST HAVE 3 LETTERS  OR  SPACES'))
    enter(b'B:TEST.NAD', b'NEW  FILE? Y/N', b'N\x1b[24;28H')
    def next_name(answer):
        enter(answer, b'\x1b=!%', b'!\x1b[24;23H%\x1b[24;24H')
    next_name(b'Y' if name == b'ALPHA' else b'N')

    def fields(values, final):
        for value, pos in zip(values, (b'##', b'#2', b'%&', b'%:', b'%M', b"'+")):
            enter(value, b'\x1b='+pos, ROW(pos))
        enter(values[-1], b'Y/N__\x1b=3Q', b'Q\x1b[24;47H' if final else b'Q\x1b[24;45H')

    if name:
        fields([name,b'12',b'MAIN',b'CITY',b'WA',b'90000',b'DEV'], False)
        next_name(b'Y')
    if not stop:
        if not name:
            enter(b'EXIT', b'\x1b=##', ROW(b'##'))
            for pos in (b'#2', b'%&', b'%:', b'%M', b"'+"):
                enter(b'', b'\x1b='+pos, ROW(pos))
            enter(b'', b'\x1b=/Q', b'Q\x1b[24;26H')
            enter(b'8', b'Y/N__\x1b=3Q', b'Q\x1b[24;')
        else:
            fields([b'EXIT']+[b'']*6, True)
        enter(b'Y', b'HARDCOPY OF THE FILE? Y/N', b'N\x1b[24;40H')
        enter(b'N', b'PRINT OUT? Y/N', b'N\x1b[24;62H')
        enter(b'Y', ready, ready)
        enter(b'A:BYE' if stock else b'EXIT', b'System halted', b'System halted')
    # session terminates the simulator after the final marker. For an
    # interrupted append that is the next name prompt, before NAD's EXIT.
    return session(args.simulator, disks, commands, initial_prompt=b'A>' if stock else HINT)


def expected(names):
    out = b'FIRST RECORD OF FILE'.ljust(116)+b'%04d'%(len(names)+1)+b' '*8
    for number, name in enumerate(names,2):
        values = [name,b'12',b'MAIN',b'CITY',b'WA',b'90000',b'DEV']
        out += b''.join(v.ljust(n) for v,n in zip(values,[30,6,20,10,10,10,30]))
        out += b'%04d'%number+b' '*8
    return out


def run(args, work, key):
    disks = work/'disks'
    stock = key == 'stock'
    a, b = disks/'drivea.dsk', disks/'driveb.dsk'
    if stock:
        disks.mkdir()
        shutil.copyfile(args.stock,a)
        subprocess.run(['mkfs.cpm','-f','ibm-3740',b],cwd=work,check=True)
    else:
        shutil.copytree(args.images/key,disks)
        shutil.copyfile(ROOT/'sdk/banked/diskdefs', work/'diskdefs')
        check(digest(a.read_bytes()) == json.loads((disks/'map.json').read_text())['boot_sha256'],key)
    boot = digest(a.read_bytes())
    user = '0:' if stock else '31:'

    def copy(src,dst):
        subprocess.run(['cpmcp','-T','raw','-f','ibm-3740' if stock else 'banked',b,src,dst],
                       cwd=work,check=True)

    copy(args.nad,user+'NAD.COM')
    results = {}
    names = []
    for case, name in [('create',b'ALPHA'),('append',b'BETA'),('interrupt',b'LOST'),
                       ('reopen',b''),('retry',b'GAMMA'),('verify',b'')]:
        interrupted = case == 'interrupt'
        trace = exercise(args,disks,key,name,interrupted)
        check(digest(a.read_bytes()) == boot,'boot changed')
        path = work/case
        copy(user+'TEST.NAD',path)
        data = path.read_bytes()
        if name and not interrupted:
            names.append(name)
        check(data == expected(names),(key,case,len(data),data[-128:]))
        if not interrupted:
            for number, value in enumerate(names,2):
                for field in (value.ljust(30),b'ACCOUNT NUMBER:  %04d'%number):
                    check((ROW(field) if key.startswith('ansi') else field) in trace,(key,case,field))
            check(b'LOST' not in trace,case)
        results[case] = dict(records=len(data)//128,sha256=digest(data))
    return dict(boot=boot,files=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('images','stock','simulator','nad'):
        parser.add_argument('--'+option,type=Path,required=True)
    args = parser.parse_args()
    for k,v in vars(args).items():
        setattr(args,k,v.resolve())
    profiles = {}
    for key in ['stock']+sorted(expected_profiles(),reverse=True):
        print(key,file=sys.stderr)
        with tempfile.TemporaryDirectory() as tmp:
            profiles[key] = run(args,Path(tmp),key)
        check(profiles[key]['files'] == profiles['stock']['files'],key)
    print(json.dumps(dict(nad=digest(args.nad.read_bytes()),simulator=digest(args.simulator.read_bytes()),
                          profiles=profiles),indent=2,sort_keys=True))
