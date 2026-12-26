#!/usr/bin/env python3
"""Execute release boot sectors, CCP, SYSGEN and cold boot with synthetic I/O.

Use the shipped system and actual populated filesystem. Model the disk at
the physical-sector boundary and intercept BIOS character calls. This is
independent of trs80gp and does not test a desktop, floppy timing or video.
"""
import argparse
import ctypes as C
from hashlib import sha256
import json
from pathlib import Path
import tempfile

from add_cpm_file_to_dmk import add_file, extract_raw
from build_montezuma_extended_790k import LOGICAL_SECTOR_ORDER
from build_z80pack_image import symbols
from test_model2_release_media import decoded
from test_model2_screen import cpu_library
from platform_release import HEADING, VERSION
import test_sysgen_install
from test_usq import SHIM


VIDEO = """
#include <string.h>
static BYTE upper[2048], video[2048];
static int mapped;
void io_out(BYTE port, BYTE high, BYTE value) {
    int enable = (value & 0x80) != 0;
    if (port != 0xff || mapped == enable) return;
    memcpy(enable ? upper : video, memory+0xf800, 2048);
    memcpy(memory+0xf800, enable ? video : upper, 2048);
    mapped = enable;
}
"""

ENGINE = """
int watches[8];
int proceed(int budget) {
    cpu_error=0;
    tmax=100000000;
    for(int i=0;i<budget;i++) {
        for(int j=0;j<8;j++) if(PC==watches[j]) return j;
        cpu_state=ST_SINGLE_STEP;
        cpu_z80();
        if(cpu_error) return -cpu_error;
    }
    return -1000;
}
void finish(int a) {
    A=a; F=(a==0?Z_FLAG:0);
    PC=memory[SP] | (memory[(SP+1)&65535]<<8);
    SP+=2;
}
"""


def digest(data):
    return sha256(data).hexdigest()


class Machine:
    def __init__(self, directory, z80pack, staged, model2, disks, log):
        self.model2, self.disks, self.log = model2, disks, log
        self.counts = {'read': 0, 'write': 0}
        self.output = bytearray()
        self.polls = 0
        source = SHIM[:SHIM.index('static void (*hook)')]
        if model2:
            source = source.replace('void io_out(BYTE l, BYTE h, BYTE d) {}', VIDEO)
        self.lib = cpu_library(directory, z80pack, source+ENGINE)
        self.lib.finish.argtypes = [C.c_int]
        self.lib.finish.restype = None
        self.lib.proceed.argtypes = [C.c_int]
        self.mem = (C.c_ubyte*65536).in_dll(self.lib, 'memory')
        self.pc = C.c_ushort.in_dll(self.lib, 'PC')
        self.reg = {k: C.c_ubyte.in_dll(self.lib,k) for k in 'ABCDEHL'}
        self.watch = (C.c_int*8).in_dll(self.lib, 'watches')
        build = staged/'build'
        bios = symbols(build/('trs80m2/bios.lst' if model2 else 'bios/bios.lst'))
        disk = symbols(build/('trs80m2/disk.lst' if model2 else 'system/disk.lst'))
        self.bios = bios
        if model2:
            boot = symbols(build/'trs80m2/boot.lst')
            assert disks[0][512:516] == b'BOOT'
            self.mem[0x1000:0x1200] = disks[0][512:1024]
            self.pc.value = 0x1004
            slots = [boot['M2_XFER'], -1, disk['M2_XFER'], -1]
        else:
            boot = symbols(build/'trs80/boot.lst')
            stage = symbols(build/'trs80/stage1.lst')
            self.mem[0x4300:0x4500] = disks[0][:512]
            self.pc.value = int.from_bytes(disks[0][1:3],'little')
            assert self.pc.value == boot['BOOT']
            slots = [boot['READSECTOR'], stage['M4_READ'], disk['DC_READ'], disk['DC_WRITE']]
        self.watch[:] = slots + [bios[k] for k in ('BIOS','BIOCONST','BIOCONIN','BIOCONOT')]

    def transfer(self, event):
        a,b,c,d,e,h,l = (self.reg[k].value for k in 'ABCDEHL')
        ptr = h*256+l
        if self.model2:
            unit, cyl, sector = a,d,e
            assert c in (0x80,0xa0) and cyl < 77
            writing = c == 0xa0
            size = 512 if cyl else 128
            assert 1 <= sector <= (16 if cyl else 26)
            at = (3328+(cyl-1)*8192 if cyl else 0)+(sector-1)*size
        else:
            unit, writing, size = 0, event == 3, 512
            if event == 0:
                cyl, side, sector = 0,0,3
            elif event == 1:
                cyl, side, sector = a,b,c
            else:
                cyl, side, sector, drive = (self.mem[self.bios[k]] for k in
                    ('BIO_PCYL','B_PSide','BIO_PSEC','B_PDrive'))
                assert drive in (1,2,4,8)
                unit = drive.bit_length()-1
            assert side in (0,1) and cyl < 80
            at = ((cyl*2+side)*10+LOGICAL_SECTOR_ORDER.index(sector-1))*size
        if unit >= len(self.disks):
            self.lib.finish(0x80)
            return
        data = self.disks[unit]
        assert ptr+size <= 65536 and at+size <= len(data)
        if writing:
            data[at:at+size] = bytes(self.mem[ptr:ptr+size])
        else:
            self.mem[ptr:ptr+size] = data[at:at+size]
        self.counts['write' if writing else 'read'] += 1
        self.reg['H'].value, self.reg['L'].value = divmod((ptr+size)&65535,256)
        self.lib.finish(0)

    def command(self, keys, marker):
        pending = bytearray(keys)
        start = len(self.output)
        try:
            for _ in range(100000):
                event = self.lib.proceed(20000000)
                if event < 0:
                    raise RuntimeError(f'Z80 stop {event} at {self.pc.value:04X}')
                if event < 4:
                    self.transfer(event)
                elif event == 4:
                    # Boot code no longer owns the transient program area.
                    self.watch[0] = self.watch[1] = self.watch[4] = -1
                elif event == 5:
                    # Do not type ahead into a cold-start suppression
                    # check or the BDOS output pause/cancel path.
                    self.polls += 1
                    self.lib.finish(255 if self.polls > 2048 else 0)
                elif event == 6:
                    self.polls = 0
                    if not pending:
                        text = bytes(self.output[start:])
                        if marker not in text:
                            raise ValueError(f'missing {marker!r}: {text[-240:]!r}')
                        return
                    self.lib.finish(pending.pop(0))
                else:
                    self.polls = 0
                    self.output.append(self.reg['C'].value)
                    self.lib.finish(0)
            raise RuntimeError('guest event limit')
        finally:
            self.log.write_bytes(self.output)


def run(folder, staged, out, z80pack):
    out.mkdir(parents=True)
    report = json.loads((folder/'report.json').read_text())
    target = report['target']
    assert target in ('trs80gp','trs80m2')
    model2 = target == 'trs80m2'
    image = folder/report['image']
    master = image.read_bytes()
    assert digest(master) == report['sha256']
    raw = bytearray(decoded(master)[2] if model2 else extract_raw(master))
    reserved = 3328+3*8192 if model2 else 20480
    destination = bytearray(b'\xe5'*reserved+raw[reserved:])
    source = raw.copy()
    if not model2:
        test_sysgen_install.OUT = out
        add_file(source,'SETBSYS.COM',test_sysgen_install.setup_program())
    result = dict(target=target, system_sha256=digest(master),
                  scope='Z80 execution with simulated physical sector transfers and BIOS console')
    for phase in ('install', 'cold'):
        disks = [source,destination] if phase == 'install' else [destination.copy()]
        with tempfile.TemporaryDirectory() as temp:
            log = out/(phase+'.bin')
            m = Machine(Path(temp), z80pack, staged, model2, disks, log)
            m.command(b'',b'A0>')
            m.command(b'VER\r',(HEADING+' candidate' if VERSION in ('1.3', '1.4') else HEADING).encode('ascii'))
            if phase == 'install':
                if not model2:
                    m.command(b'SETBSYS\r',b'B SYSTEM READY')
                m.command(b'SYSGEN SYSTEM.SYS B:\r',b'Proceed (Y/N)?')
                m.command(b'Y',b'System installed and verified')
                assert destination[reserved:] == raw[reserved:] and source[:reserved] == raw[:reserved]
                differences = [(i,a,b) for i,(a,b) in enumerate(zip(raw[:reserved],destination)) if a != b]
                assert differences == ([] if model2 else [(7018,0xe0,0xa0)]), differences[:8]
                assert m.counts['write'] > 0
            else:
                if not model2:
                    m.command(b'RSX UNLOAD ADM3A\r',b'A0>')
                limit = 57344 if model2 else 54272
                m.command(b'STAT MEM\r',f'Maximum loadable COM: {limit} bytes'.encode())
                m.command(b'STAT /VER\r',b'STAT 1.0')
                m.command(b'CONFIG\rF', b'Active H/M/V bytes: 192 0 0')
                m.command(b'\x03\x03', b'A0>')
                m.command(b'RSX LOAD NDR\r', b'A0>')
                m.command(b'NDR WORK A0:\r', b'A0>')
                m.command(b'PATH\r', b'WORK')
                m.command(b'RSX UNLOAD NDR\r', b'A0>')
                m.command(b'STAT MEM\r', f'Maximum loadable COM: {limit} bytes'.encode())
                m.command(b'HELP VAR\r', b'Enable variables')
                m.command(b'Q', b'A0>')
                assert disks[0][:reserved] == destination[:reserved]
                result.update(com_bytes=limit, filesystem_unchanged=True,
                              checks=['SYSGEN', 'installed cold boot', 'VER', 'STAT MEM',
                                      'CONFIG F', 'NDR/PATH', 'RSX unload', 'HELP VAR'],
                              installed_protected_sha256=digest(destination[:reserved]))
            result[phase] = dict(m.counts, transcript_sha256=digest(log.read_bytes()))
    assert image.read_bytes() == master
    result['status'] = 'PASS'
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(target,'PASS Z80 install and cold boot')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('system','staged','output'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--z80pack',type=Path,default=Path.home()/'projects/git/z80pack')
    args = parser.parse_args()
    run(args.system.resolve(),args.staged.resolve(),args.output.resolve(),args.z80pack.resolve())
