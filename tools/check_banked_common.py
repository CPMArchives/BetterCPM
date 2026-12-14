#!/usr/bin/env python3
"""Replay both Stage 2 fixtures with the common and private sections linked together."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

import check_banked_calls as calls
import check_banked_services as services
from check_banked_calls import ROOT, ORIGIN, assemble, check, digest, provider

DATA = ROOT / 'docs/engineering/evidence/2.0-common-review'
STAGING = 0xF000  # Disposable in the fixture only, before USER starts.


class Layout:
    regions = ('GATE', 'TABLES', 'ADAPTERS', 'OUTER', 'ECHO', 'LEAF', 'PRINT', 'REJECT',
               'MOVEBYTES', 'COLD', 'DATA0', 'FACTS', 'XSTACK', 'WINDOW', 'NDRVIEW', 'BOUND')

    def __init__(self, work, args, timer, upper_stack=False, reserve_ndr=False):
        self.upper_stack = upper_stack
        self.reserve_ndr = reserve_ndr
        source = (f'TIMER EQU {int(timer)}\nNDRSPACE EQU {int(reserve_ndr)}\n'
                  + (DATA / 'gates.mac').read_text())
        raw, s = assemble(work, args.assembler, 'split', source, 0x4000)
        self.sym = s
        check(s['OSBASE'] == 0x4000 < s['OSEND'] <= 0x6000, 'OS placement')
        check(0x6000 <= s['PROVBASE'] < s['PROVEND'] <= 0x6800, 'provider placement')
        check(s['BOUND'] == 0x4000+len(raw) and s['GATE'] == ORIGIN, 'bad linked length')
        self.os = raw[:s['OSEND']-0x4000]
        self.rsx = raw[s['PROVBASE']-0x4000:s['PROVEND']-0x4000]
        self.common = raw[ORIGIN-0x4000:]
        check(STAGING+len(self.rsx) < ORIGIN-1, 'staging collision')
        check(s['TABLES']-ORIGIN == 78 and s['ADAPTERS']-s['TABLES'] == 817
              and s['NDRVIEW']-s['WINDOW'] == 128 and s['XSTACK']-s['FACTS'] == 8,
              'public object or transfer size changed')
        check(s['BOUND']-s['NDRVIEW'] == 320*reserve_ndr and s['BOUND'] < 65536,
              'optional table or guard would overflow')
        check(65536-s['NDRVIEW'] >= 256, 'less than one page left at 62 KiB')
        # Check the complete external JP table, including the extension vectors.
        targets = ['BDOSIN', 'COLD', 'WARM'] + [f'V{i}' for i in range(2, 25)]
        for i, label in enumerate(targets):
            check(self.common[3*i:3*i+3] == b'\xc3' + s[label].to_bytes(2, 'little'),
                  f'bad public jump to {label}')

    def prepare(self, fixture, *, services):
        # Copy only bank 2's private part after selecting it in the original setup.
        select = '        LD A,2\n        OUT (21),A\n'
        check(fixture.count(select) == 1, 'ambiguous bank 2 setup')
        copy = (f"        LD HL,{STAGING}\n        LD DE,{self.sym['PROVBASE']}\n"
                f"        LD BC,{len(self.rsx)}\n        LDIR\n")
        if self.upper_stack:
            check(fixture.count('07000H') == 2, 'unexpected user stack references')
            fixture = fixture.replace('07000H', '0F800H')
        if self.reserve_ndr:
            done = '        JP DONE\n'
            check(services and fixture.count(done) == 1, 'missing sentinel check site')
            fixture = fixture.replace(done, '''        LD HL,BOUND-320
        LD BC,320
NDRCHK: LD A,(HL)
        CP 0A5H
        JP NZ,FAIL
        INC HL
        DEC BC
        LD A,B
        OR C
        JR NZ,NDRCHK
        JP DONE
''')
        return fixture.replace(select, select+copy)

    def install(self, image):
        for start, block in ((self.sym['OSBASE'], self.os), (STAGING, self.rsx)):
            # DS gaps are FF in the assembler, host image padding is zero.
            check(set(image[start:start+len(block)]) in ({255}, {0}), 'fixture overlap')
            image[start:start+len(block)] = block

    def private(self):
        return {name: dict(size=len(data), sha256=digest(data))
                for name, data in [('bank0', self.os), ('bank2', self.rsx)]}


def run_calls(work, args, layout):
    s = dict(layout.sym, MAPPER=layout.sym['LEAF'])
    echo = provider(work, args.assembler, 'echo', 'ER_DISPATCH', s['DOECHO'], s['TABLES'])
    fdf = provider(work, args.assembler, 'fdf', 'FD_DISPATCH', 0x2100, s['TABLES'])
    check(s['DOECHO'] == 0x2000 and len(echo) <= 256 and len(fdf) <= 0x2f8, 'leaf overlap')
    pair = (echo.ljust(256, b'\0') + fdf).ljust(2048, b'\0')
    # The older probe has just one leaf, FDF. Stage its private dispatch
    # alongside the two providers so the setup LDIR installs all three.
    dispatch = s['DOLEAF'] - (s['DOECHO'] - 8)
    check(dispatch+3 <= len(pair), 'leaf JP outside provider block')
    pair = pair[:dispatch] + b'\xc3\x00\x21' + pair[dispatch+3:]
    return [calls.probe(work, args, layout.common, s, pair, split, layout=layout)
            for split in (0xC000, 0x8000)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--simulator', type=Path, required=True)
    args = parser.parse_args()
    if not args.assembler:
        parser.error('specify --assembler or put z80asm on PATH')
    args.assembler = args.assembler.resolve()
    args.simulator = args.simulator.resolve()
    baseline = services.DATA / 'results.json'
    previous = json.loads(baseline.read_text())
    check(digest(args.simulator.read_bytes()) == previous['simulator_sha256'], 'wrong cpmsim')
    records = []
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work / 'disks').mkdir()
        for upper, ndr in ((False, False), (True, False), (False, True)):
            for timer in (False, True):
                layout = Layout(work, args, timer, upper, ndr)
                result = services.build(work, args, timer, layout=layout)
                result.update(user_sp='F800' if upper else '7000', private=layout.private())
                if not timer and not ndr:
                    result['calls'] = run_calls(work, args, layout)
                records.append(result)
    normal = records[0]
    check(sum(normal['sizes'].values()) == normal['total'], 'cost ledger')
    files = [DATA / 'gates.mac', baseline, calls.DATA / 'probe.mac', services.DATA / 'probe.mac',
             Path(calls.__file__), Path(services.__file__), Path(__file__).resolve()]
    files.extend(ROOT / 'src' / f for f in services.FILES)
    print(json.dumps(dict(
        scope='Isolated common-memory review, Stage 2 fixtures with private OS stand-ins',
        assembler_sha256=digest(args.assembler.read_bytes()),
        simulator_sha256=digest(args.simulator.read_bytes()),
        sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in files},
        saved=previous['normal']['total']-normal['total'],
        remaining_with_ndr_reservation=65536-256-62*1024-records[4]['total'],
        remaining={str(k): 65536-256-k*1024-normal['total'] for k in (60, 61, 62)},
        runs=records), indent=2))


if __name__ == '__main__':
    main()
