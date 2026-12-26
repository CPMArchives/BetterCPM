#!/usr/bin/env python3
"""Exercise the original DRI XSUB against the checked 56 KiB System Disk."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import itertools
import json
from pathlib import Path
import re
import shutil

from build_ccp import assemble
from build_profiles import PROFILES, profile_inputs
from build_z80pack_image import DEFAULT_FORMAT, disk_definition
from fdf_format import select_fdf
import pds_layout
from run_validation_rom_submit import INV, ccp, commands, returning, tables
from run_validation_returning import sha
from startup_record import build as startup
from platform_release import HEADING
from test_z80pack_sysgen_install import session

ROOT = Path(__file__).resolve().parents[1]


def qualify(image, simulator, suite, output):
    fmt = select_fdf(ROOT/'metadata/DISK.FDF', DEFAULT_FORMAT)
    slots = fmt.raw_record_map()
    profile = profile_inputs(PROFILES['cpmsim-fullram'], ROOT/'src/system/layout.inc')[0]
    system = profile['symbols']['LY_SYS']
    original = image.read_bytes()
    command = json.loads((ROOT/'metadata/distribution.json').read_text())['cold_start_command']
    expected = startup(command, system_base=system)
    if len(original) != fmt.image_bytes or profile['symbols']['LY_TPA'] != 0xe106:
        raise ValueError('expected the checked Standard 1.4 cpmsim System Disk')
    files, hashes = {}, {}
    for name in ('SUBMIT.COM', 'XSUB.COM', 'IN42.COM'):
        path = INV + ('probes/' if name == 'IN42.COM' else 'reference/software/') + name
        hashes[name] = returning.pinned(suite, path)
        files[name] = (suite/path).read_bytes()
    output.mkdir(parents=True)
    seed = output/'seed'
    seed.mkdir()
    (output/'diskdefs').write_text(disk_definition(fmt))
    scratch = seed/'driveb.dsk'
    scratch.write_bytes(b'\xe5'*fmt.image_bytes)
    source = ccp.MARKER.read_text().replace("@ID@", "LAST42")
    # Inspect the live hook before Function 10 consumes the next record.
    lines = commands('dri')
    lines.insert(lines.index('B:IN42'), 'STAT MEM')
    batch = ('\r\n'.join(lines)+'\r\n').encode()
    if len(batch) > 128:
        raise ValueError('unexpected batch size')
    files['RUN42.SUB'] = batch.ljust(128, b'\x1a')
    for name, data in files.items():
        tables.put(scratch, name, data)
        if tables.readback(scratch, name) != data:
            raise ValueError(f'incorrect B0:{name}')
    marker = assemble(Path.home()/'bin/z80asm', source, output/'mark.bin', output/'mark.lst', 0x100)
    tables.put(scratch, 'LAST42.COM', marker)

    def run(ids):
        ids, loaded = ids[:3], ids[3]
        label = ''.join(map(str, ids)) + ('-rsx' if loaded else '')
        work = output/label
        disks = work/'disks'
        disks.mkdir(parents=True)
        saved = startup(command, system_base=system, history=ids[0], mcl=ids[1], variables=ids[2])
        raw = bytearray(original)
        for index in range(2):
            at = slots[1+index]*128
            part = slice(128*index, 128*(index+1))
            if raw[at:at+128] != expected[part]:
                raise ValueError('unexpected System Disk startup record')
            raw[at:at+128] = saved[part]
        (disks/'drivea.dsk').write_bytes(raw)
        shutil.copyfile(scratch, disks/scratch.name)
        for letter in 'cd':
            (disks/f'drive{letter}.dsk').write_bytes(b'\xe5'*fmt.image_bytes)
        prompt = b'\rA0>  \rA0> '
        steps = [(b'RSX LOAD ANSISCRN\r', prompt, 10)] if loaded else []
        steps += [(b'STAT MEM\r', prompt, 10),
                 (b'B:SUBMIT B:RUN42\r', b'MARK LAST42 DU B/00 TAIL[ FINAL]', 12),
                 (b'', prompt, 10), (b'DIR $$$.SUB\r', prompt, 10),
                 (b'B:IN42\r', b'B:IN42 \r\n', 10), (b'', None, 0.25),
                 (b'MANUAL\r', prompt, 10), (b'STAT MEM\r', prompt, 10)]
        if loaded:
            steps.extend([(b'RSX UNLOAD ANSISCRN\r', prompt, 10), (b'STAT MEM\r', prompt, 10)])
        log = work/'transcript.bin'
        data = session(simulator, disks, steps, log, initial_prompt=prompt)
        results = re.findall(rb'IN42 count=(\d+) data=([A-Z0-9]+)', data)
        plan = pds_layout.layout(pds_layout.header(*ids), system)
        sizes = [int(x) for x in re.findall(rb'Maximum loadable COM:\s*(\d+) bytes', data)]
        cost = 0
        if loaded:
            maps = re.findall(rb'([0-9A-F]{4})-([0-9A-F]{4}) (\d+) Loaded RSX allocation', data)
            if len(maps) != 3 or len(set(maps)) != 1:
                raise AssertionError(f'{label}: RSX lost or changed {maps}')
            high, low, count = maps[0]
            cost = int(count)
            if int(high, 16)+1 != plan['low'] or int(low, 16)+cost != plan['low'] or cost != 2816:
                raise AssertionError(f'{label}: unexpected RSX map')
        gate = plan['low'] - 3 - cost
        page = (gate & 0xff00) - 0xa00
        reservation = f'{gate-1:04X}-{page:04X} {gate-page:05d} DRI XSUB reservation'.encode()
        limit = plan['unloaded_com'] - cost
        limits = [limit, page-256, limit] + ([plan['unloaded_com']] if loaded else [])
        if (results != [(b'07', b'BATCH42'), (b'06', b'MANUAL')] or data.count(b'NO FILE') != 1
                or (HEADING+' - cpmsim').encode('ascii') not in data or reservation not in data
                or sizes != limits or b'PATH: $$: | A0: | C0:' not in data
                or b'MARK LAST42 DU B/00 TAIL[ FIRST]' not in data
                or b'Xsub Already Present' in data or sha(scratch) != sha(disks/scratch.name)):
            raise AssertionError(f'{label}: incorrect XSUB results or recovery {results} {sizes}')
        print(label, sizes[0], 'BATCH42, release and MANUAL passed', flush=True)
        return label, dict(gateway=f"{gate:04X}", com_bytes=sizes[0], active_bytes=sizes[1],
                           recovered_bytes=sizes[-1], transcript_sha256=sha(log))

    choices = itertools.product(range(4), range(2), range(4), (False, True))
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = dict(pool.map(run, choices))
    if image.read_bytes() != original or len(rows) != 64 or rows['200']['com_bytes'] != 57344:
        raise AssertionError('incomplete coverage or changed System Disk')
    record = dict(image_sha256=sha(image), simulator_sha256=sha(simulator), suite=returning.SUITE,
                  inputs=hashes, profiles=rows, runner_sha256=sha(Path(__file__)))
    (output/'standard14-xsub.json').write_text(json.dumps(record, indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for item in ('image', 'simulator', 'suite', 'output'):
        parser.add_argument('--'+item, type=Path, required=True)
    args = parser.parse_args()
    qualify(args.image.resolve(), args.simulator.resolve(), args.suite.resolve(), args.output.resolve())
