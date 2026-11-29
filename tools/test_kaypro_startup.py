#!/usr/bin/env python3
"""Verify the saved default startup command on a clean Kaypro II/IV cold boot."""
import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from kaypro_control import KayproSession, compile_harness, sha
from test_kaypro_admin import ready
from test_kaypro_hardware import config
from startup_record import parse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--emulator-home', type=Path,
                        default=Path.home()/'CPM/VirtualKaypro')
    args = parser.parse_args()
    image = args.image_dir.resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    candidate = json.loads((image/'candidate.json').read_text())
    model = candidate['model']
    for letter in 'ab':
        shutil.copyfile(image/f'disks/drive{letter}.logdisk',
                        out/f'drive{letter}.logdisk')
    shutil.copyfile(image/'diskdefs', out/'diskdefs')

    tracks = (image/'system-tracks.bin').read_bytes()
    system_base = candidate['layout']['SYSTEM']
    startup = parse(tracks[128:384], system_base=system_base)
    if startup != 'SUBMIT STARTUP':
        raise AssertionError(f'Unexpected cold-start command: {startup!r}')
    startup_file = out/'STARTUP.SUB'
    subprocess.run(['cpmcp', '-T', 'raw', '-f', 'bettercpm-kaypro',
                    str(image/'disks/drivea.logdisk'), '0:STARTUP.SUB',
                    str(startup_file)], cwd=out, check=True)
    data = startup_file.read_bytes()
    padded = data.ljust((len(data)+127)//128*128, b'\x1a')
    if hashlib.sha256(padded).hexdigest() != candidate['files']['STARTUP.SUB']['cpm_sha256']:
        raise AssertionError('Bundled STARTUP.SUB differs from its build manifest')

    jar = args.emulator_home/'VirtualKaypro.jar'
    provenance = compile_harness(jar, out/'classes')
    disks = [out/'drivea.logdisk', out/'driveb.logdisk']
    with KayproSession(jar, out/'classes',
                       config(args.emulator_home, out, model, disks), out) as session:
        screen = session.wait_screen('BetterCP/M 1.3 - Kaypro', 120)
        prompt = ready(session, 120)
        if 'BetterCP/M 1.3 - Kaypro' not in prompt:
            prompt = screen + '\n' + prompt
        if 'BetterCP/M 1.3 - Kaypro' not in prompt:
            raise AssertionError('Default banner did not appear before the prompt')
        (out/'cold-boot-screen.txt').write_text(prompt)

    result = {'status': 'PASS', 'model': model,
              'saved_startup': startup, 'banner': 'BetterCP/M 1.3 - Kaypro II/IV',
              'startup_file_sha256': sha(startup_file),
              'system_image_sha256': sha(image/'disks/drivea.logdisk'),
              'emulator': provenance}
    (out/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(f'PASS: Kaypro {model} default startup and sign-on')


if __name__ == '__main__':
    main()
