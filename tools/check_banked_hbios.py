#!/usr/bin/env python3
"""Measure RomWBW firmware boundaries on the emulated Standard host."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

from check_banked_calls import assemble, check, digest
from romwbw_media import image
from test_romwbw_system import Terminal


def run(args, work):
    src = Path(__file__).parent / 'fixtures/banked-hbios.mac'
    code, labels = assemble(work, args.assembler, 'boundary', src.read_text(), 256)
    check(labels['START'] == 0x8400 and len(code) < 0x8d00, 'probe placement')
    shutil.copyfile(args.system, work/'system.img')
    (work/'data.img').write_bytes(image(bytes(20480), b'\0', [
        ('BOUND.COM', code), ('BOUND.DAT', bytes(range(256))+bytes(range(128)))]))
    cmd = [str(args.simulator), '--romwbw='+str(args.rom), '--disk0=system.img', '--disk1=data.img',
           '--boot=2', '--no-config', '--strict-io', '--escape=none', '--max-instructions=800000000']
    term = Terminal(args.simulator, work, command=cmd)
    try:
        term.prompt()
        term.send('CONFIG /LOGICAL=B /UNIT=3', 'B: binding updated.')
        records = []
        for _ in range(2):
            term.type_command('B:BOUND')
            records.append(term.expect(r'HBIOS 80/8E apps 89\+3 split 8000 DMA OK IFF=[01]', 8))
            term.prompt()
    finally:
        term.close()
    check(records[0] == records[1], 'firmware changed across warm entry')
    return dict(host='Standard, emu_avw', probe=digest(code), result=records,
                inputs={p.name: digest(p.read_bytes()) for p in [args.rom, args.system, args.simulator, src]})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('system', 'simulator', 'rom'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    for key, value in vars(args).items():
        setattr(args, key, value.resolve())
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(run(args, Path(tmp)), indent=2))
