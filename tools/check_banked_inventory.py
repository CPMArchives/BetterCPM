#!/usr/bin/env python3
"""Exercise the Stage 6 inventory checker with small, synthetic MMU traces."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import tempfile

from check_banked_calls import check
from check_banked_module_matrix import guest, inventory


def trial(work, report):
    def observe(layout, count=3, restored=0):
        (work/'inventory.trace').write_text(f"1 49152\n{count} {report['split']}\n")
        # The fourth bank in the negative case is allocated but never used.
        (work/'mapping.trace').write_text(
            f'0 0000 0\n2 f900 0\n{restored} f900 0\n1 0100 0\n0 f900 0\n1 0100 0\n')
        return inventory(work, layout)

    check(observe(report)['allocated'] == 3, 'valid inventory failed')
    for case in ('allocation', 'return', 'overlap', 'spare', 'boundary', 'capacity'):
        changed = deepcopy(report)
        memory = changed['memory']
        if case == 'overlap':
            memory['private_banks'][2]['bank'] = 1
        elif case == 'spare':
            memory['spare_banks'].append(2)
        elif case == 'boundary':
            memory['shared'][1]['start'] -= 1
        elif case == 'capacity':
            memory['ram_bytes'] += memory['shared_bytes']
        try:
            observe(changed, count=4 if case == 'allocation' else 3,
                    restored=1 if case == 'return' else 0)
        except ValueError:
            continue
        raise ValueError(f'accepted incorrect {case}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        for key in sorted(guest.expected_profiles()):
            trial(Path(tmp), json.loads((args.images/key/'map.json').read_text()))
            print(f'{key} passed one valid trace and six negative cases')
