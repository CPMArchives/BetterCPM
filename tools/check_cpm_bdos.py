#!/usr/bin/env python3
"""Run one comparison COM on disposable copies of z80pack's two CP/M systems."""
import argparse
import json
import os
from pathlib import Path
import pty
import re
import select
import shutil
import struct
import subprocess
import tempfile
import time

from check_banked_calls import ROOT, assemble, check, digest

SOURCE = ROOT/'docs/engineering/evidence/cpm-bdos-comparison/compare.mac'
SKEW = (1,7,13,19,25,5,11,17,23,3,9,15,21,2,8,14,20,26,6,12,18,24,4,10,16,22)


def quiet_boot(system):
    # The distributed PROFILE.SUB installs console RSXs and probes for a
    # terminal. Rename that file on the in-memory copy only.
    copy = bytearray(system)
    for i in range(64):
        pos = (52+SKEW[i//4]-1)*128+(i%4)*32
        if copy[pos] == 0 and bytes(c & 127 for c in copy[pos+1:pos+12]) == b'PROFILE SUB':
            copy[pos+1] = ord('X')
    return bytes(copy)


def fixture(code):
    # IBM 3740, two reserved tracks, 1 KiB blocks, 64 directory entries.
    check(0 < len(code) <= 1024, 'probe must fit one block')
    image = bytearray(b'\xe5'*(77*26*128))

    def write(record, data):
        track, slot = divmod(record, 26)
        offset = ((track+2)*26+SKEW[slot]-1)*128
        image[offset:offset+len(data)] = data

    directory = bytearray()
    for block, name, data in [(2, b'BDIFF   COM', code), (3, b'SHARED  DAT', b'control')]:
        records = (len(data)+127)//128
        directory.extend(struct.pack('<B11s4B16s', 0, name, 0, 0, 0, records, bytes([block])))
        for i in range(records):
            write(block*8+i, data[128*i:128*(i+1)].ljust(128, b'\0'))
    directory[32+10] |= 0x80  # T2, SYS
    write(0, directory)
    return bytes(image)


def boot(work, sim, system, probe):
    disks = work/'disks'
    disks.mkdir(exist_ok=True)
    a, b = disks/'drivea.dsk', disks/'driveb.dsk'
    a.write_bytes(system)
    b.write_bytes(probe)
    master, slave = pty.openpty()
    try:
        with subprocess.Popen([sim, '-z', '-m', '00', '-d', disks], cwd=work,
                              stdin=slave, stdout=slave, stderr=slave) as child:
            out = bytearray()
            sent = key = second = False
            deadline = time.monotonic()+12
            try:
                while time.monotonic() < deadline:
                    if not select.select([master], [], [], 0.1)[0]:
                        if child.poll() is not None:
                            break
                        continue
                    chunk = os.read(master, 4096)
                    if not chunk:
                        break
                    out.extend(chunk)
                    if not sent and re.search(rb'A\d*>', out):
                        os.write(master, b'B:BDIFF\r')
                        sent = True
                    if sent and not key and b'~' in out:
                        os.write(master, b'K')
                        key = True
                    if key and not second and b'^' in out:
                        os.write(master, b'Z')
                        second = True
            finally:
                if child.poll() is None:
                    child.kill()
                child.wait()
    finally:
        os.close(master)
        os.close(slave)
    matches = re.findall(rb'\[([0-9A-F]{34})\]', out)
    check(child.returncode == 0 and second and len(matches) == 1, f'bad guest run: {out[-650:]!r}')
    check(a.read_bytes() == system and b.read_bytes() == probe, 'disk changed')
    printed = re.findall(rb'\{(A(?:!B)?)\}', out)
    check(len(printed) == 1, 'delimiter test failed')
    raw = bytes.fromhex(matches[0].decode())
    check(raw[10] < 4 and raw[13:15] == b'ZK',
          f'local open or console control failed: {raw.hex()} {out[-320:]!r}')
    return dict(system_sha256=digest(system), raw=raw.hex(), version_hl=raw[:2][::-1].hex(),
                delimiter_a=raw[2:3].hex(), unknown_hl=raw[3:5][::-1].hex(),
                free_dma=raw[5:8].hex(), other_user_a=raw[8:9].hex(),
                other_user_f8=bool(raw[9]), own_user_a=raw[10:11].hex(),
                console_ready_a=raw[11:12].hex(), direct_fe_a=raw[12:13].hex(),
                direct_ff_a=raw[13:14].hex(), console_input_a=raw[14:15].hex(),
                query_after_user_17_a=raw[15:16].hex(), read_65536_a=raw[16:].hex(),
                print_9=printed[0].decode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cpmsim', type=Path, help='z80pack cpmsim directory with disks/library')
    args = parser.parse_args()
    root = args.cpmsim.resolve()
    sim = root/'cpmsim'
    asm = shutil.which('z80asm')
    check(asm, 'Udo Munk z80asm required')
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        code, _ = assemble(work, Path(asm), 'compare', SOURCE.read_text(), 0x100)
        image = fixture(code)
        runs = {}
        for name, version in [('cpm22-1.dsk', '0022'), ('cpm3-1.dsk', '0031')]:
            system = (root/'disks/library'/name).read_bytes()
            runs[name] = boot(work, sim, quiet_boot(system), image)
            runs[name]['original_sha256'] = digest(system)
            check(runs[name]['version_hl'] == version, 'unexpected system version')
    print(json.dumps(dict(checker_sha256=digest(Path(__file__).read_bytes()),
                          helper_sha256=digest((ROOT/'tools/check_banked_calls.py').read_bytes()),
                          simulator_sha256=digest(sim.read_bytes()),
                          assembler_sha256=digest(Path(asm).read_bytes()),
                          source_sha256=digest(SOURCE.read_bytes()), com_sha256=digest(code),
                          fixture_sha256=digest(image), runs=runs), indent=2))


if __name__ == '__main__':
    main()
