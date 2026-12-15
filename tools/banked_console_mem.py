"""Build and check the private STAT MEM report for the polling console only."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

from banked_file_mutations import directives
from build_distribution import prepare_profile, select_profile, source_identity, stage_sources
from check_banked_calls import ROOT, assemble, check, digest
import check_banked_ccp as launch
from check_banked_ccp_files import put
from check_banked_files import RECORD, equates, replace

DATA = ROOT/'docs/engineering/evidence/2.0-console'
QUERY = DATA/'memquery.mac'
CLIENT = DATA/'statmem.inc'
PROBE = DATA/'maptest.mac'
STAT = Path('src/utilities/stat.mac')
BUILDER = Path('tools/build_stat.py')
SOURCES = [Path(__file__).resolve(), QUERY, CLIENT, PROBE, ROOT/STAT, ROOT/BUILDER]
SPLITS = (0x8000, 0xc000)
REFUSED = b'\r\nSTAT MEM requires matching BetterCP/M Banked build.\r\n'


def install(work, args, disk, params, sizes):
    """Bind the query to the linked disk payload before sealing the boot CRC."""
    origin = 0x540
    check(0x100+sizes['kernel'] <= origin, 'query overlaps kernel')
    prefix = equates(**{k: params[k] for k in ('SPLIT', 'GET', 'WINDOW')})
    query, syms = assemble(work, args.assembler, 'memquery', prefix+QUERY.read_text(), origin)
    check(syms['MEMQUERY'] == origin and syms['MAPID'] == origin+len(query)-16, 'query layout')
    put(disk, origin, query[:-16]+bytes(16), 0x600)
    # The checksum sector and identifier itself cannot participate in the hash.
    tag = hashlib.sha256(b'BCPM console map v1\0'+disk[RECORD:]).digest()[:16]
    start = syms['MAPID']-RECORD
    disk[start:start+16] = tag
    sizes['memquery'] = len(query)
    return tag


def listing(layout, linked, sizes, split):
    s = layout.sym
    gate, bound = s['GATE'], s['BOUND']
    abi = sizes.get('ndr_abi')
    check(abi in (None, 1, 2), 'unsupported NDR profile')
    names = 0 if abi == 2 else launch.NAMES
    stack = bound+names
    margin = 65536-bound-launch.STACK
    ccp = linked[2]['CCP_ENTRY']
    bdos = linked[0]['LY_BDOS']
    check(gate == 0xf900 and stack+launch.STACK <= 65536 and
          max(ccp+sizes['ccp'], bdos+sizes['bdos'], s['PROVEND'], s['OSEND']) <= split,
          'invalid STAT memory layout')

    def row(base, length, owner):
        return f'{base:04X}-{base+length-1:04X}  {length:5}  {owner}\r\n'

    head = ('\r\nBetterCP/M Banked 1.0   Memory map (cpmsim trial)\r\n'
            f'MMU split {split:04X}h   TPA {gate-256} bytes ({(gate-256)//1024} KiB)\r\n'
            '\r\nAddress    Bytes  Application view\r\n'
            + row(0, 256, 'Bank 1 page zero')
            + row(256, split-256, 'TPA in bank 1')
            + row(split, gate-split, 'TPA in shared RAM'))
    view = row(bound, names, 'Packed NDR names' if abi else 'Guard for optional NDR names') if names else ''
    summary = (f'NDR ABI {abi}, {margin-names} bytes free in common RAM' if abi else
               f'Common margin {margin} bytes, {margin-names} after NDR guard')
    body = (row(gate, bound-gate, 'Common gateway and data')
            + view
            + row(stack, launch.STACK, 'Application entry stack')
            + row(stack+launch.STACK, margin-names, 'Unassigned common RAM')
            + summary+'\r\n'
            + '\r\nAddress    Bytes  Selected private allocations\r\n'
            + row(ccp, sizes['ccp'], 'Bank 0 CCP')
            + row(s['OSBASE'], len(layout.os), 'Bank 0 gateway continuation')
            + row(bdos, sizes['bdos'], 'Bank 0 BDOS including stack')
            + row(s['PROVBASE'], len(layout.rsx), 'Bank 2 gateway continuation'))
    return head.encode(), body.encode()


def build(work, args, layout, linked, sizes, tags):
    """Reassemble just the trial utility in a separate copy of the checked tree."""
    root = work/'mem-build'
    stage_sources(root, work/'standard')
    # Retain the source revision from the prepared workspace. Recompute
    # all source hashes and the checked profile after composing MEMREPORT.
    shutil.copyfile(work/'standard/profile-state.json', root/'build-state.json')
    for name in (STAT, BUILDER):
        check((root/name).read_bytes() == (ROOT/name).read_bytes(), f'STAT input drift: {name}')
    ids = b''.join(tags[s] for s in SPLITS)
    check(tags[0x8000] != tags[0xc000], 'split identity collision')
    lo, body = listing(layout, linked, sizes, 0x8000)
    hi, body2 = listing(layout, linked, sizes, 0xc000)
    check(body == body2, 'common report drift')
    tables = equates(BMWARM=layout.sym['BIOS']+3, BMGATE=layout.sym['GATE'])
    for name, raw in [('BMJUMPS', layout.common[:78]), ('BMIDS', ids),
                      ('BMLOW', lo+b'$'), ('BMHIGH', hi+b'$'), ('BMBODY', body+b'$')]:
        tables += name+':\n'+directives(raw)+'\n'
    client = CLIENT.read_text().replace('; @linked-map@', tables)
    src = root/STAT
    src.write_text(replace(src.read_text(), 'MEMREPORT:', 'MEMBAD:', client))
    profile = select_profile('cpmsim-fullram', 'z80pack')
    identity = source_identity(profile, root)
    root = prepare_profile(work/'mem-profile', 'z80pack', identity, profile, source_root=root)
    out = work/'mem-bin'
    env = dict(os.environ, BETTERCPM_BUILD_CONTEXT=str(root/'build/profile/context.json'))
    subprocess.run([sys.executable, '-B', str(BUILDER), '--assembler', str(args.assembler),
                    '--output-dir', str(out), '--identity-state', 'development'],
                   cwd=root, env=env, check=True, stdout=subprocess.DEVNULL)
    code = (out/'STAT.COM').read_bytes()
    check(8192 < len(code) <= 10240 and code.count(ids) == 1, 'STAT allocation or ID drift')
    stale = bytearray(code)
    for offset in (15, 31):
        stale[code.index(ids)+offset] ^= 1
    (out/'stale.com').write_bytes(stale)
    probe, labels = assemble(work, args.assembler, 'maptest', PROBE.read_text(), 0x100)
    check(labels['IDS'] == 0x100+len(probe) and len(probe)+32 <= 2*RECORD, 'map probe layout')
    (out/'maptest.com').write_bytes((probe+ids).ljust(2*RECORD, b'\0'))
    return dict(sha256=digest(code), bytes=len(code), stale_sha256=digest(stale),
                profile_ids={f'{s:04X}': tags[s].hex() for s in SPLITS})


def program(work, stale):
    code = (work/'mem-bin'/('stale.com' if stale else 'STAT.COM')).read_bytes()
    return code.ljust((len(code)+RECORD-1)//RECORD*RECORD, b'\0')


def expected(split):
    # Independent, byte-exact acceptance criteria for the linked map.
    check(split in SPLITS, 'unexpected split')
    tpa = (b'0100-7FFF  32512  TPA in bank 1\r\n8000-F8FF  30976  TPA in shared RAM\r\n'
           if split == 0x8000 else
           b'0100-BFFF  48896  TPA in bank 1\r\nC000-F8FF  14592  TPA in shared RAM\r\n')
    return (b'\r\nBetterCP/M Banked 1.0   Memory map (cpmsim trial)\r\n'
            + f'MMU split {split:04X}h   TPA 63488 bytes (62 KiB)\r\n'.encode()
            + b'\r\nAddress    Bytes  Application view\r\n'
              b'0000-00FF    256  Bank 1 page zero\r\n'+tpa+
              b'F900-FEAF   1456  Common gateway and data\r\n'
              b'FEB0-FFAF    256  Guard for optional NDR names\r\n'
              b'FFB0-FFCF     32  Application entry stack\r\n'
              b'FFD0-FFFF     48  Unassigned common RAM\r\n'
              b'Common margin 304 bytes, 48 after NDR guard\r\n'
              b'\r\nAddress    Bytes  Selected private allocations\r\n'
              b'1E00-3F95   8598  Bank 0 CCP\r\n'
              b'4000-4129    298  Bank 0 gateway continuation\r\n'
              b'6000-6D8E   3471  Bank 0 BDOS including stack\r\n'
              b'6000-6059     90  Bank 2 gateway continuation\r\n')
