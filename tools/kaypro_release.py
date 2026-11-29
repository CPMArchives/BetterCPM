#!/usr/bin/env python3
"""Build a release-identity Kaypro image without changing runtime inputs."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', choices=('II', 'IV'), required=True)
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--assembler', type=Path,
                        default=Path.home() / 'bin/z80asm')
    args = parser.parse_args()
    command = [sys.executable, '-B', str(ROOT/'tools/build_kaypro.py'),
               '--model', args.model, '--work', str(args.work),
               '--assembler', str(args.assembler), '--release']
    subprocess.run(command, cwd=ROOT, check=True)
    image_dir = (args.work.resolve()/'profiles'/f'kaypro-{args.model.lower()}'/
                 'kaypro/build/kaypro')
    candidate_path = image_dir/'candidate.json'
    candidate = json.loads(candidate_path.read_text())
    if (candidate.get('target') != 'kaypro' or
            candidate.get('model') != args.model):
        parser.error('builder produced a different platform candidate')
    candidate['status'] = 'release identity; guest checks pending'
    candidate_path.write_text(json.dumps(candidate, indent=2)+'\n')
    print(image_dir, flush=True)


if __name__ == '__main__':
    main()
