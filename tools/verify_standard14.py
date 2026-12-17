#!/usr/bin/env python3
"""Bind the Standard 1.4 feature freeze to tested cpmsim media and receipts."""
import argparse
from itertools import product
import json
from pathlib import Path

from build_cpmsim_compat import PAIRS, ROOT
from run_validation_returning import sha
from run_validation_rom import SUITE


def read(path):
    return json.loads(path.read_text())


def check(value, expected, name):
    if value != expected:
        raise ValueError(f'{name}: expected {expected}, got {value}')


def production(folder, runs, source_root=ROOT):
    report = read(folder/'report.json')
    cases = read(folder/'acceptance/results.json')
    xsub = read(runs/'standard14-xsub.json')
    check(report['profile'], 'cpmsim-fullram', 'System Disk profile')
    check(report['source']['profile']['symbols']['LY_TPA'], 0xe106, 'default gateway')
    for name, digest in report['source']['inputs'].items():
        check(sha(source_root/name), digest, name)
    disk = sha(folder/report['image'])
    check(report['sha256'], disk, 'System Disk')
    check(report['package_sha256'], sha(folder/'SYSTEM.SYS'), 'install package')
    check(read(folder/'checked-package.json')['compatibility_id'], report['compatibility_id'], 'private ID')
    for key in ('filesystem', 'file_integrity', 'config_fingerprint', 'boot'):
        check(report['validation'][key], 'PASS', key)
    result = report['validation']['acceptance']
    check(result['status'], 'PASS', 'production acceptance')
    check(result['cases'], 23, 'acceptance count')
    check(len(cases), result['cases'], 'acceptance details')
    for key in ('unloaded_tpa', 'shipped_startup_tpa'):
        check(result[key], 57344, key)
    check(cases['boundary'], dict(fit_bytes=57344, rejected_bytes=57472,
          returns=['RET', 'JP 0', 'BDOS 0', 'BIOS WBOOT'], maps=[57344]*4), 'COM boundary')
    for key in ('install-disk', 'install-package'):
        check(cases[key], dict(filesystem_unchanged=True, cold_boot=True, tpa=57344), key)
    check(cases['export']['exact_host_package'], True, 'SYSGEN export')
    check(xsub['suite'], SUITE, 'CP/M suite')
    check(xsub['runner_sha256'], sha(source_root/'tools/qualify_standard14_cpmsim.py'), 'XSUB runner')
    check(xsub['image_sha256'], disk, 'XSUB disk')
    check(xsub['simulator_sha256'], report['simulator_sha256'], 'XSUB simulator')
    rows = xsub['profiles']
    check(len(rows), 64, 'XSUB count')
    for h, m, v in product(range(4), range(2), range(4)):
        base = f'{h}{m}{v}'
        for label, cost in ((base, 0), (base+'-rsx', 2816)):
            row = rows[label]
            check(sha(runs/label/'transcript.bin'), row['transcript_sha256'], label)
            check(row['recovered_bytes'], rows[base]['com_bytes'], label+' recovery')
            check(row['com_bytes']+cost, rows[base]['com_bytes'], label+' RSX')
            gate = int(row['gateway'], 16)
            check(row['com_bytes'], (gate-256)//128*128, label+' COM')
            check(row['active_bytes'], (gate & 0xff00)-0xb00, label+' active XSUB')
    check(rows['200']['com_bytes'], 57344, 'default PDS')
    return dict(source=report['source']['revision'], profile=report['profile'],
                image_sha256=disk, package_sha256=report['package_sha256'],
                compatibility_id=report['compatibility_id'], files=len(report['included']),
                free_bytes=report['free_bytes'], validation=report['validation'],
                acceptance=cases, xsub=dict(bare=32, with_ansiscrn=32, default=rows['200'],
                default_with_ansiscrn=rows['200-rsx'], receipt_sha256=sha(runs/'standard14-xsub.json'))), xsub


def paired(root, comparison, xsub):
    ledger = root/'results/rom-current-only.json'
    base, extra = read(ledger), read(comparison)
    check(extra['baseline_sha256'], sha(ledger), 'comparison baseline')
    for item in (base, extra):
        check(item['suite_revision'], SUITE, 'paired suite')
        check(set(item['runs']), set(PAIRS), 'paired media')
    for name, digest in xsub['inputs'].items():
        check(base['files'][name], digest, name)
    check(base['original_sha256'], xsub['simulator_sha256'], 'paired simulator')
    check(base['required'], {'P': 273, 'PASS_CONTROLLED': 157, '-': 0, 'NOT_CAPTURED': 0}, 'generic')
    check(base['withheld'], {}, 'withheld cases')
    check(len(base['profiles']), 32, 'paired XSUB count')
    for row in base['profiles'].values():
        check(row['outcome'], 'BATCH42 and release', 'paired XSUB')
    check(len(extra['matched']), 14, 'separate matches')
    check(sorted(extra['differences']), ['0154','0385','0387','0411','0490','0580'], 'differences')
    media = {}
    for label, name in PAIRS.items():
        folder = root/'source/build'/name
        record = base['runs'][label]
        receipt = folder/'rom/rom-xip-qualification.json'
        xip = read(receipt)
        check(sha(receipt), record['qualification_sha256'], label+' XIP receipt')
        for key in ('protected_xip_qualified', 'cpu_write_rejected', 'dma_write_rejected',
                    'control_change_rejected', 'function_182_before_and_after_warm_boot'):
            check(xip[key], True, label+' '+key)
        for key, file in [('hex_sha256','rom/rom-boot.hex'), ('system_disk_sha256','rom-disks/drivea.dsk')]:
            check(sha(folder/file), record[key], label+' '+file)
            check(xip[key], record[key], label+' '+key)
        check(extra['runs'][label]['hex_sha256'], record['hex_sha256'], label+' comparison')
        ram = sha(folder/'disks/drivea.dsk')
        check(ram, record['ram']['disks']['drivea.dsk'], label+' RAM disk')
        check(record['capacities']['default-bare'], [54272, 54400], label+' COM')
        media[label] = dict(rom_hex_sha256=record['hex_sha256'], rom_disk_sha256=record['system_disk_sha256'],
                            ram_disk_sha256=ram, protected_xip=True, default_com_bytes=54272)
    return dict(profile='D506h current-only', generic=base['required'], xsub_profiles=32,
                comparison_matches=sorted(extra['matched']), differences=extra['differences'],
                ledger_sha256=sha(ledger), comparison_sha256=sha(comparison), media=media)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('production', 'xsub', 'paired', 'comparison', 'output'):
        parser.add_argument('--'+option, required=True, type=Path)
    args = parser.parse_args()
    checked, xsub = production(args.production, args.xsub)
    pairs = paired(args.paired, args.comparison, xsub)
    evidence = dict(scope='BetterCP/M (Standard) 1.4 Phase 5, cpmsim only', suite=SUITE,
                    simulator_sha256=xsub['simulator_sha256'], inputs=xsub['inputs'],
                    production=checked, optional=pairs)
    args.output.write_text(json.dumps(evidence, indent=2)+'\n')
    print('PASS Standard 1.4 cpmsim feature freeze')
