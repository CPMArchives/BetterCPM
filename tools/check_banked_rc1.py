#!/usr/bin/env python3
"""Exercise the extracted RC1 media with the Standard regression and a live E swap."""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import check_banked_integration as test
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_modules import expected_profiles
from check_banked_stage7_capacity import seed


class Run:
    def __init__(self, ansi, first, disk, replacement):
        self.ansi, self.first = ansi, first
        self.disk, self.replacement = disk, replacement

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)
        if self.first:
            x(b'SWAP\r', row(b'Swap now'))
            self.disk.rename(self.disk.with_suffix('.original'))
            self.replacement.rename(self.disk)
            reply = x(b'K', prompt)
            check(row(b'Swap passed') in reply, reply[-200:])
        reply = x(b'GWRITE\r' if self.first else b'GREAD\r', prompt)
        check(row(b'Random I/O passed') in reply, reply[-300:])
        x(b'exit\r', b'System halted', b'System halted')


def run(work, key, args, programs):
    disks = work/'disks'
    shutil.copytree(args.images/key, disks)
    shutil.copyfile(ROOT/'sdk/banked/diskdefs', work/'diskdefs')
    report = json.loads((disks/'map.json').read_text())
    boot = disks/'drivea.dsk'
    check(digest(boot.read_bytes()) == report['boot_sha256'], key)
    b = disks/'driveb.dsk'
    for name, data in programs.items():
        (work/'seed').write_bytes(data)
        subprocess.run(['cpmcp','-T','raw','-f','banked',b,'seed','31:'+name+'.COM'],
                       cwd=work,check=True)
    e = disks/'drivee.dsk'
    original = seed(False, {'MEDIA.DAT': b'A'*128})
    incoming = seed(False, {'OTHER.DAT': b'X'*2048, 'MEDIA.DAT': b'B'*128})
    e.write_bytes(original)
    replacement = work/'next.dsk'
    replacement.write_bytes(incoming)
    traces = []
    for first in (True,False):
        session = Run(key.startswith('ansi'), first, e, replacement)
        _, trace, _, _ = test.console.run_console(work,args,report['split'],key,scenario=session)
        traces.append(trace)
        check(e.read_bytes() == incoming and e.with_suffix('.original').read_bytes() == original, 'E changed')
        check(digest(boot.read_bytes()) == report['boot_sha256'], 'boot changed')
        out = work/str(first)
        subprocess.run(['cpmcp','-T','raw','-f','banked',b,'31:RNDTEST.DAT',out],cwd=work,check=True)
        expected = bytearray(257)
        for i in range(15,256,16):
            expected[i] = i
        expected[2], expected[127], expected[128], expected[129], expected[256] = 165,90,107,124,212
        check(out.read_bytes() == b''.join(bytes([v])*128 for v in expected), 'grouped close')
    return dict(boot=report['boot_sha256'], grouped=digest(out.read_bytes()), traces=traces,
                media=[digest(original),digest(incoming)])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('images','simulator'):
        parser.add_argument('--'+arg, type=Path, required=True)
    args = parser.parse_args()
    args.simulator = args.simulator.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = (test.FIXTURES/'banked-grouped-close.mac').read_text()
        programs = {'SWAP': assemble(root,'z80asm','swap',(test.FIXTURES/'banked-swap.mac').read_text(),256)[0]}
        for mode, name, block, buf in [(1,'GWRITE',0x7fee,0xbfc0),(2,'GREAD',0xbfee,0x7fc0)]:
            header = f'MODE EQU {mode}\nBACKWARD EQU 1\nBLOCK EQU {block}\nBUFFER EQU {buf}\n'
            programs[name] = assemble(root,'z80asm',name.lower(),header+source,256)[0]
        profiles = {k:run(root/k,k,args,programs) for k in sorted(expected_profiles(),reverse=True)}
    print(json.dumps(dict(profiles=profiles, probes={k:digest(v) for k,v in programs.items()},
                          simulator=digest(args.simulator.read_bytes())),indent=2,sort_keys=True))
