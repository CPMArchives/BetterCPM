#!/usr/bin/env python3
"""Exercise a prelinked private catalog and staged RSX admission on cpmsim."""
import argparse
from dataclasses import dataclass
import json
import re
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

import check_banked_calls as calls
import check_banked_common as common
import check_banked_rsx_integrity as integrity
import model_banked_rsx as model
from check_banked_calls import ROOT, ORIGIN, assemble, check, digest
from check_banked_rsx_integrity import PLAN, WORKER, crc
from model_banked_rsx import START, STOP, word, put

DATA = ROOT / 'docs/engineering/evidence/2.0-rsx-recipes'
DIRECTORY, SECOND, POOL, LIMIT = 0x5000, 0x5280, 0x5500, 0x6000
STAGE, MANAGER, SHA, RECEIVE = 0x2000, 0x4300, 0x6500, 0x2500
NAMES = ('NDR', 'STATEFUL', 'ANSI')


@dataclass
class Item:
    module: model.Module
    raw: bytes
    writable: int
    packet: bytes
    record: bytes


def compile_item(work, args, m, ref):
    carrier = (args.workspace / 'build/rsx' / (m.name+'.RSX')).read_bytes()
    check(digest(carrier) == ref['input_sha256'], 'unreviewed input')
    link = word(carrier, 10)
    code, symbols = integrity.provider(work, args.assembler, m.name, link)
    check(len(code) == len(m.payload) and carrier[512:512+len(code)] == code, 'fixture drift')
    ranges = integrity.fields(m.name, symbols)
    skip = integrity.validate(m, ranges)
    raw = integrity.relocate(m, code.ljust(m.span, b'\0'), link, 0)
    canonical = integrity.immutable(m, raw, 0, skip)
    check(digest(canonical) == ref['canonical_sha256'] and
          [list(pair) for pair in ranges] == ref['writable_ranges'], 'map drift')
    table = integrity.plan(m, START, crc(canonical), ranges)
    packet = bytes(2) + table[2:] + bytes.fromhex(digest(raw))
    check(len(m.payload) <= m.span <= 0x1000, 'reference staging capacity')
    check(40 <= len(packet) <= SHA-PLAN and m.span <= 0x4000-STAGE, 'private capacity')
    # Keep the declarations for rebuilding bindings. The merged events replace
    # both word lists. No legacy header or executable carrier is installed.
    tail = m.pack()[64+2*(len(m.static)+len(m.live)):m.metadata]
    record = struct.pack('<H8sH', 12+len(packet)+len(tail), m.name.encode().ljust(8),
                         len(packet)) + packet + tail
    return Item(m, raw, ranges[0][0], packet, record)


def catalog(items, high):
    # Two roots refer to the same physical records. Opposite placements
    # exercise different bases with unchanged identity and event arrays.
    active = {}
    cursor = STOP if high else START
    for name, item in items.items():
        size = item.module.span
        base = cursor-size if high else cursor
        active[name] = model.stage(item.module, base)
        cursor = base if high else base+size
    root = bytearray(model.directory(active, 1+int(high), ()))
    pool = bytearray(4*len(items))
    slot, addresses = 16, {}
    for index, (name, item) in enumerate(items.items()):
        m = item.module
        address = POOL+len(pool)
        struct.pack_into('<HH', pool, 4*index, slot, address)
        struct.pack_into('<HHH', root, slot+26, address, len(item.record), crc(item.record))
        pool.extend(item.record)
        addresses[name] = (slot, address, active[name].base)
        slot += 32 + 4*len(m.hooks) + 12*len(m.exports) + 8*len(m.imports)
    check(slot == len(root) <= SECOND-DIRECTORY and POOL+len(pool) <= LIMIT, 'catalog capacity')
    put(root, 14, 0)
    put(root, 14, crc(root))
    return bytes(root), bytes(pool), addresses


def build(work, args, file, origin, **params):
    text = (DATA/file).read_text().replace('        INCLUDE crc.inc', (DATA/'crc.inc').read_text())
    constants = ''.join(f'{key} EQU {value}\n' for key, value in params.items())
    return assemble(work, args.assembler, Path(file).stem, constants+text, origin)


def simulate(work, args, image):
    file = work/'case.bin'
    file.write_bytes(b'\xff\x00\x00' + image)
    run = subprocess.run([args.simulator, '-z', '-m', '00', '-d', 'disks', '-x', file.name],
                         cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=10)
    check(run.returncode == 0, 'cpmsim failed')
    return run


def hash_trial(work, args, sha, symbols, raw):
    # Subtract a matched invocation with a single RET in place of SHA256.
    # Both runs compare against the same digest before they exit.
    stub, _ = assemble(work, args.assembler, 'hashcost', f"""
        ASEG
        ORG 0
        LD SP,07400H
        LD HL,{START}
        LD BC,{len(raw)}
        CALL {SHA}
        LD HL,{symbols['HASH']}
        LD DE,0100H
        LD B,32
TEST:   LD A,(DE)
        CP (HL)
        JR NZ,FAIL
        INC HL
        INC DE
        DJNZ TEST
        LD A,'#'
        OUT (1),A
FAIL:   LD A,0AAH
        OUT (160),A
        LD A,080H
        OUT (160),A
        HALT
        END
""", 0)
    expected = bytes.fromhex(digest(raw))
    image = bytearray(65536)
    image[:len(stub)] = stub
    image[256:288] = expected
    image[START:START+len(raw)] = raw
    image[SHA:SHA+len(sha)] = sha

    def cycles():
        run = simulate(work, args, image)
        match = re.search(rb'CPU executed (\d+) t-states', run.stdout)
        check(match and b'#' in run.stdout, 'SHA-256 digest or timing mismatch')
        return int(match[1])

    measured = cycles()
    image[SHA] = 0xc9
    image[symbols['HASH']:symbols['HASH']+32] = expected
    return measured-cycles()


def trial(work, args, layout, items, catalogs, name, high, split, worker, sha, sha_sym):
    s = layout.sym
    root, pool, addresses = catalogs[high]
    selected = SECOND if high else DIRECTORY
    slot, address, base = addresses[name]
    item = items[name]
    span = item.module.span
    reference, _ = integrity.provider(work, args.assembler, name, base)
    check(reference.ljust(span, b'\0') == integrity.relocate(item.module, item.raw, 0, base),
          'assembly mismatch')
    manager, ms = build(work, args, 'manager.mac', MANAGER, PRIMARY=DIRECTORY,
                        SECOND=SECOND, DIRLEN=len(root),
                        POOL=POOL, SLOTS=POOL, POOLSIZE=len(pool), POOLCRC=crc(pool),
                        NSLOTS=len(items), STAGE=STAGE, PLAN=PLAN,
                        **{k: s[k] for k in ('STATE','WINDOW','TRIAL','XTOP','MOVEBYTES','LEAF')})
    receiver, rs = build(work, args, 'receiver.mac', RECEIVE, PLAN=PLAN, VERIFY=WORKER,
                         SHA256=SHA, HASH=sha_sym['HASH'])
    probe, ps = build(work, args, 'probe.mac', 0, SPLIT=split, STAGE=STAGE, PLAN=PLAN,
                      BASE=base, SPAN=span, PACKLEN=len(item.packet), RECIPE=address,
                      WRITABLE=item.writable, SLOT=selected+slot, DIRBASE=selected, MANAGE=MANAGER,
                      RECLEN=len(receiver), SHALEN=len(sha),
                      **{k: s[k] for k in ('STATE','GATE','BOUND')})
    shim, _ = build(work, args, 'inject.mac', s['DOLEAF'], FAULT=ps['FAULT'], PLAN=PLAN,
                    PACKLEN=len(item.packet), RECEIVE=RECEIVE, CRC16=rs['CRC16'])
    check(ms['MANAGE'] == MANAGER and rs['RECEIVE'] == RECEIVE and
          ps['DISPATCH'] == s['OSDISP'] and s['DOLEAF']+256 == RECEIVE, 'entry mismatch')
    check(len(sha)+SHA < 0x6f00 and WORKER+len(worker) <= PLAN and
          len(receiver) <= 768 and len(layout.rsx) <= 256, 'bank 2 overlap')
    image = bytearray(65536)
    # All DS gaps are disposable. Keep the already measured common image intact.
    for origin, block, limit in (
            (0, probe, 0xd000), (STAGE, item.raw, 0x4000),
            (0x4000, layout.os, MANAGER), (MANAGER, manager, DIRECTORY),
            (DIRECTORY, catalogs[0][0], SECOND), (SECOND, catalogs[1][0], POOL),
            (POOL, pool, LIMIT), (0xd000, shim, 0xd100), (0xd100, receiver, 0xd400),
            (0xd400, layout.rsx, 0xd500), (0xd500, worker, 0xd700),
            (0xda00, sha, 0xe000), (0xe000, reference.ljust(span, b'\0'), ORIGIN-1),
            (ORIGIN, layout.common, 65536)):
        check(origin+len(block) <= limit, 'image overlap')
        image[origin:origin+len(block)] = block
    run = simulate(work, args, image)
    matches = re.findall(rb'>RRRRIWRRRR([0-9A-F]{2})([0-9A-F]{2})<', run.stdout)
    check(len(matches) == 1,
          f'{name} at {base:04X}: {run.stdout[-420:]!r}')
    return dict(module=name, split=f'{split:04X}', directory=f'{selected:04X}', base=f'{base:04X}',
                image_sha256=digest(b'\xff\x00\x00' + image),
                observed_stack_bytes=[int(x, 16) for x in matches[0]],
                manager_sha256=digest(manager), status='PASS',
                manager_bytes=len(manager), receiver_bytes=len(receiver))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path, help='checked cpmsim-fullram/z80pack root')
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--simulator', type=Path, required=True)
    args = parser.parse_args()
    if not args.assembler:
        parser.error('specify --assembler or put z80asm on PATH')
    args.assembler = args.assembler.resolve()
    args.simulator = args.simulator.resolve()
    simulator = digest(args.simulator.read_bytes())
    prior = json.loads(integrity.COMMON.read_text())
    check(simulator == prior['simulator_sha256'], 'wrong cpmsim')
    baseline = integrity.DATA/'results.json'
    pinned = json.loads(baseline.read_text())
    modules, _ = model.layouts(args.workspace)
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work/'disks').mkdir()
        layout = common.Layout(work, args, False)
        check(digest(layout.common) == prior['runs'][0]['sha256'], 'common image drift')
        worker, _ = assemble(work, args.assembler, 'verify',
                             (integrity.DATA/'verify.mac').read_text(), WORKER)
        check(digest(worker) == pinned['worker_sha256'], 'worker drift')
        sha, symbols = build(work, args, 'sha256.mac', SHA)
        items = {n: compile_item(work, args, modules[n], pinned['modules'][n]) for n in NAMES}
        costs = {n: hash_trial(work, args, sha, symbols, i.raw) for n, i in items.items()}
        costs['full_arena_pattern'] = hash_trial(work, args, sha, symbols,
                                                 bytes(range(256))*((STOP-START)//256))
        catalogs = [catalog(items, high) for high in (False, True)]
        check(catalogs[0][1] == catalogs[1][1], 'catalog depends on placement')
        runs = [trial(work, args, layout, items, catalogs, name, high, split, worker, sha, symbols)
                for split in (0xc000, 0x8000) for high in (False, True) for name in NAMES]
    check(len({r['manager_sha256'] for r in runs}) == 1, 'placement-specific manager')
    inputs = [Path(__file__).resolve(), Path(model.__file__), Path(calls.__file__),
              Path(common.__file__), Path(integrity.__file__), baseline, integrity.COMMON,
              integrity.DATA/'verify.mac', common.DATA/'gates.mac',
              *sorted(DATA.glob('*.mac')), DATA/'crc.inc', *(integrity.SOURCE/f for f in integrity.FILES)]
    records = {n: dict(recipe_bytes=len(i.record), packet_bytes=len(i.packet),
                       packet_chunks=(len(i.packet)+127)//128, fresh_chunks=len(i.raw)//128,
                       allocation_sha256=digest(i.raw)) for n, i in items.items()}
    print(json.dumps(dict(scope='Isolated prelinked catalog, polling, disposable private staging',
                          assembler_sha256=digest(args.assembler.read_bytes()),
                          simulator_sha256=simulator, common_bytes=len(layout.common),
                          common_sha256=digest(layout.common), worker_bytes=len(worker),
                          sha_code_and_constants=symbols['HASH']-SHA,
                          sha_scratch=SHA+len(sha)-symbols['HASH'],
                          directory_bytes_each=len(catalogs[0][0]), pool_bytes=len(catalogs[0][1]),
                          pool_sha256=digest(catalogs[0][1]), records=records,
                          hash_t_states_above_ret=costs,
                          sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in inputs},
                          runs=runs), indent=2))


if __name__ == '__main__':
    main()
