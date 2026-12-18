#!/usr/bin/env python3
"""Cross-check recorded Stage 6 trials against supplied cpmsim media."""
import argparse
import json
from pathlib import Path

from check_banked_calls import ROOT, check, digest
from check_banked_modules import expected_profiles

DATA = ROOT/'docs/engineering/evidence/2.0-reference-build'


def read(name):
    data = json.loads((DATA/(name+'.json')).read_text())
    return data.get('profiles', data)


def verify(images, ccs):
    profiles = expected_profiles()
    suites = {}
    for suffix in ('', '-matrix', '-providers', '-packages', '-monitor', '-dispatch',
                   '-dependencies', '-shells'):
        suites[suffix] = read('modules'+suffix)
        check(set(suites[suffix]) == profiles, 'profile coverage '+suffix)
    stacks = read('modules-leaf-stack')
    reservations = read('reservations')
    for key in sorted(profiles):
        image = images/key
        raw = (image/'drivea.dsk').read_bytes()
        boot = digest(raw)
        report = json.loads((image/'map.json').read_text())
        monitor, abi, split = key.split('/')
        check((report['recovery']['variant'], report['abi'], report['split']) ==
              (monitor, int(abi[-1]), int(split, 16)), key+' profile')
        sdk = suites[''][key]
        matrix = suites['-matrix'][key]
        check(boot == report['boot_sha256'] == sdk['original'] == sdk['runs']['hot']['disk']
              == reservations['3/'+key]['boot_sha256'], key+' original')
        check(digest((image/'driveb.dsk').read_bytes()) == report['data_sha256'], key+' data')
        check(matrix['boot'] == sdk['runs']['cold']['disk'], key+' cold provisioning')
        kernel = digest(raw[:349*128]+raw[350*128:])
        check(kernel == sdk['os'] and all(sdk['runs'][mode]['os_after'] == kernel
              for mode in ('hot', 'cold', 'badcold')), key+' OS identity')
        check(matrix['tpa'] == suites['-shells'][key]['tpa'] == 63488 and
              matrix['free'] == (481 if abi == 'abi1' else 737), key+' memory')
        for case in ('live', 'minimal', 'retry'):
            run = matrix['no_spare'][case]
            check(run['allocated'] == 3 and run['split'] == report['split']
                  and run['service_returns'] > 0, key+' '+case)
        for fault in range(1, 5):
            check(matrix['fault'+str(fault)]['events'][-1] == 'dispatch closed', key+' recovery')
        for fault in (5, 6):
            events = matrix['rollback'+str(fault)]['events']
            check(events[0] == 'call 324c' and events[-2:] == ['call 324c', 'call 334c'],
                  key+' rollback')
        for trial in ('capacity', 'group', 'overlap', 'monitor'):
            row = suites['-monitor'][key] if trial == 'monitor' else suites['-packages'][key][trial]
            check(row['boot'] == boot and row['trace'] == matrix['changes'][trial]['trace'],
                  key+' '+trial)
        for row in (suites['-providers'][key]['hot'], suites['-dependencies'][key]['chain'],
                    suites['-dispatch'][key]['current'], suites['-shells'][key],
                    suites['-packages'][key]['large']):
            check(row['boot'] == boot, key+' base media')
        for carrier in ('compact', 'large'):
            run = stacks[carrier+'/'+key]
            check(run['boot'] == boot and run['peaks']['leaf']['bytes'] == 68
                  and len(run['calls']) == 4 and all((c['overhead'], c['used']) == (4, 64)
                  for c in run['calls']), key+' '+carrier+' stack')
        print(key, 'matched')
    compat = read('modules-compat')
    for split in ('8000', 'C000'):
        raw = (ccs/'basic/ABCDEFGHIJKLMNOP/abi2'/split/'drivea.dsk').read_bytes()
        check(digest(raw) == compat[split]['boot'] and compat[split]['count'] == 239,
              split+' CCS suite')
        print('CCS basic/abi2/'+split, 'matched')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', type=Path, required=True)
    parser.add_argument('--ccs', type=Path, required=True)
    args = parser.parse_args()
    verify(args.images, args.ccs)
