#!/usr/bin/env python3
"""Build the four shipped NDR clients in isolation and run their NDR paths in cpmsim."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

import build_distribution as distribution
import check_banked_calls as calls
import check_banked_common as common
import check_banked_ndr as ndr
from check_banked_calls import ORIGIN, ROOT, assemble, check, digest

DATA = ROOT / 'docs/engineering/evidence/2.0-ndr-clients'
CLIENTS = {
    'ccp': ('ccp/ccp', 'CN_PROMPT CN_NORMAL CCP_COUNT CCP_DATA CCP_FCB', b' [ARCHIVES] [ARCHIVES]'),
    'path': ('utilities/path', 'SHTEXT SHBUFFER ENTRY', b''),
    'help': ('help/help', 'PARSE_SOURCE SOURCE_SPEC', b''),
    'ndr': ('utilities/ndr', 'NM_READY NM_TAIL NM_TABLE',
            b'NDR transfer failed. Live names unchanged.\n'*2 + b'Named directories updated (not saved).\n'),
}
ABSENT = {
    'ccp': '        CALL CN_PROMPT',
    'path': '''        LD HL,DU
        CALL SHTEXT
        LD HL,SHBUFFER
        LD DE,BARE
        LD B,4
        CALL MATCH
        JR NOANNO
BARE:   DB 'B3:',0
NOANNO:''',
}


def build(tree, assembler, banked):
    """Keep default release inputs untouched. The builders all read this one include."""
    if banked:
        include = tree / 'src/utilities/common/ndr-client.inc'
        original = include.read_text()
        check(original.count('CN_REQUEST:') == 1, 'shared request layout changed')
        include.write_text((DATA/'client.inc').read_text() + original[original.index('CN_REQUEST:'):])
        # Only reverse lookups need a destination. Both consumers finish
        # rendering before CN_REQUEST is used for another discovery.
        for path in ('ccp/ndr.inc', 'utilities/path.mac'):
            caller = tree/'src'/path
            text, count = re.subn(r'(?m)^        LD +A,1\n        CALL +CN_CALL$',
                                  '        LD HL,CN_REQUEST+12\n        LD A,1\n        CALL CN_CALL',
                                  caller.read_text())
            check(count == 1, f'review reverse lookup site in {path}')
            caller.write_text(text)
        # NDR.COM previously assumed both 320-byte copies always succeeded.
        manager = tree/'src/utilities/ndr.mac'
        text = manager.read_text()
        for old, new in (
                ('CALL CN_CALL\n        LD HL,NM_TAIL',
                 'CALL CN_CALL\n        OR A\n        JP NZ,NM_TRANSFER\n        LD HL,NM_TAIL'),
                ('CALL CN_CALL\n        POP DE\n        JP NM_PRINT',
                 'CALL CN_CALL\n        POP DE\n        OR A\n        JP Z,NM_PRINT\n'
                 'NM_TRANSFER:\n        LD DE,NM_XMSG\n        JP NM_PRINT\n'
                 "NM_XMSG: DB 'NDR transfer failed. Live names unchanged.',13,10,'$'")):
            check(text.count(old) == 1, 'review NDR manager transaction')
            text = text.replace(old, new)
        manager.write_text(text)
    env = os.environ.copy()
    env.pop('BETTERCPM_BUILD_CONTEXT', None)
    for name in CLIENTS:
        cmd = [sys.executable, '-B', f'tools/build_{name}.py', '--assembler', str(assembler)]
        result = subprocess.run(cmd, cwd=tree, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, timeout=90)
        check(result.returncode == 0, f'{name} build failed: {result.stdout[-1200:]}')
    folder = tree / 'build'
    files = ['ccp/ccp.bin', 'ccp/ccp.rlm', 'utilities/PATH.COM', 'utilities/NDR.COM',
             'help/HELP.COM', 'rsx/NDR.RSX']
    return {f: dict(bytes=(folder/f).stat().st_size, sha256=digest((folder/f).read_bytes()))
            for f in files}


def checked_ccp(tree, assembler):
    # Prepare the actual full-RAM profile from the candidate inputs. Its
    # binary layout can differ from the ordinary standalone assembler run.
    profile = distribution.PROFILES['cpmsim-fullram']
    (tree/'SOURCE-IDENTITY.json').write_text(json.dumps(
        dict(source_commit=distribution.project_revision(ROOT))))
    identity = distribution.source_identity(profile, tree)
    checked = distribution.prepare_profile(tree.parent/'checked', 'z80pack', identity,
                                           profile, source_root=tree)
    env = dict(os.environ, BETTERCPM_BUILD_CONTEXT=str(checked/'build/profile/context.json'))
    result = subprocess.run([sys.executable, '-B', 'tools/build_ccp.py', '--assembler', str(assembler)],
                            cwd=checked, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, timeout=120)
    check(result.returncode == 0, f'checked CCP failed: {result.stdout[-700:]}')
    raw = (checked/'build/ccp/ccp.rlm').read_bytes()
    check(raw[:4] == b'BCM2' and len(raw) <= 13*512, 'checked bootstrap slot')
    return dict(bytes=len(raw), spare=13*512-len(raw), sha256=digest(raw))


def client_image(tree, name):
    """Use the complete transient, or relocate the unpacked CCP using its own fixups."""
    stem, labels, _ = CLIENTS[name]
    listing = (tree/'build'/f'{stem}.lst').read_text()
    delta = 0
    if name == 'ccp':
        inner = (tree/'build/ccp/ccp-inner.rlm').read_bytes()
        magic, version, records, base, length, size, _, count = struct.unpack_from('<4sBBHHHHH', inner)
        check((magic, version) == (b'BCM1', 1), 'unexpected inner CCP')
        delta = 0x100-base
        payload = inner[512*records:]
        check(len(payload) == length <= size and 16+2*count <= records*512, 'CCP lengths')
        code = bytearray(payload.ljust(size, b'\0'))
        for offset, in struct.iter_unpack('<H', inner[16:16+2*count]):
            check(offset+2 <= length, 'bad CCP relocation')
            word = struct.unpack_from('<H', code, offset)[0]
            struct.pack_into('<H', code, offset, word+delta)
    else:
        code = (tree/'build'/Path(stem).parent/(name.upper()+'.COM')).read_bytes()
    params = {}
    for label in ('CN_LOOK CN_CALL CN_MISS CN_REQUEST ' + labels).split():
        hits = re.findall(rf'^([0-9a-f]{{4}}) .{{27}}{label}:', listing, re.M | re.I)
        check(len(hits) == 1, f'{name}: missing or duplicate {label}')
        params[label] = int(hits[0], 16) + delta
    check(len(code) <= 0x4800 and max(params.values()) < 0x4900, 'client staging collision')
    if name == 'ccp':
        check(params['CCP_FCB'] == params['CN_REQUEST']+12, 'CCP request no longer overlaps FCB')
    return code, params


def fixture(name):
    # Keep the same resolver, grants, adapter, leaf and clobber-on-output as the NDR trial.
    old = (ndr.DATA/'probe.mac').read_text()
    dispatch = old[old.index('        DS OSDISP-$'):old.index('        DS 0C100H-$')]
    dispatch = dispatch.replace('JR Z,REVOKE', 'JP Z,DETACH\n        CP 9\n        JP Z,PRINT9')
    dispatch = dispatch.replace('        CALL RR_ENTRY', '        CALL OBSERVE\n        CALL RR_ENTRY')
    # Replace the earlier study's fixed injection with caller-specific faults.
    start = dispatch.index('; This source address')
    end = dispatch.index('GRANT:  DB', start)
    faults = (DATA/'faults.inc').read_text() if name == 'ndr' else 'GET: JP REALGET\nPUT: JP REALPUT\n'
    dispatch = dispatch[:start] + faults + dispatch[end:]
    source = (DATA/'probe.mac').read_text()
    for key, text in [('dispatch.inc', dispatch), ('adapter.mac', (ndr.DATA/'adapter.mac').read_text()),
                      ('leaf.mac', (ndr.DATA/'leaf.mac').read_text()),
                      ('scenario.inc', (DATA/f'{name}.inc').read_text()),
                      ('absent.inc', ABSENT.get(name, ''))]:
        check(source.count('        INCLUDE '+key) == 1, f'missing {key}')
        source = source.replace('        INCLUDE '+key, text)
    return source


def run(work, args, layout, name, client, resolver, provider, abi, split):
    code, labels = client
    rr, symbols = resolver
    body, nr = provider
    s = layout.sym
    end = s['NDRVIEW'] + (256 if abi == 1 else 0)
    params = dict(labels, ABI=abi, SPLIT=split, NR_BASE=0x3000, NR_SIZE=len(body),
                  NR_TABLE=nr['NR_TABLE'], NR_SERVICE=nr['NR_SERVICE'], CEILING=end,
                  REALGET=s['GET'], REALPUT=s['PUT'], PROVSIZE=len(layout.rsx), RR_ENTRY=symbols['RR_ENTRY'])
    for key in 'GATE STATE LEAF DOLEAF PROVBASE S0 VECTOR WINDOW NDRVIEW OSDISP'.split():
        params[key] = s[key]
    prefix = ''.join(f'{key} EQU {value}\n' for key, value in params.items())
    harness, marks = assemble(work, args.assembler, 'clients', prefix+fixture(name), 0)
    check(len(harness) <= 0xC800 and marks['WORKEND'] <= 0x2C00, 'setup overlap')
    image = bytearray(harness.ljust(65536, b'\0'))
    image[0x3000:0x3000+len(rr)] = rr
    image[0x4800:0x9000] = code.ljust(0x4800, b'\0')
    image[0xE000:0xE000+len(body)] = body
    image[0xE000+len(body)-320:0xE000+len(body)-300] = b'ARCHIVES\x01\x00TOOLS   \x02\x03'
    image[ORIGIN:s['NDRVIEW']] = layout.common
    layout.install(image)
    check(len(image) == 65536, 'image resized')
    file = work / 'clients.bin'
    file.write_bytes(b'\xff\x00\x00' + image)
    result = subprocess.run([args.simulator, '-z', '-m', '00', '-d', 'disks', '-x', file.name],
                            cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=10)
    marker = b'>' + CLIENTS[name][2] + b'K'
    check(result.returncode == 0 and result.stdout.replace(b'\r', b'').count(marker) == 1,
          f'{name} {abi=} {split:04X}: {result.stdout[-310:]!r}')
    return dict(client=name, abi=abi, split=f'{split:04X}', observed=marker.decode(),
                image_sha256=digest(file.read_bytes()), status='PASS')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--simulator', type=Path, required=True)
    parser.add_argument('--work', type=Path, help='retain tested candidate in a new directory')
    args = parser.parse_args()
    if not args.assembler:
        parser.error('z80asm required')
    args.assembler = args.assembler.resolve()
    args.simulator = args.simulator.resolve()
    baseline = ndr.DATA/'results.json'
    check(digest(args.simulator.read_bytes()) == json.loads(baseline.read_text())['simulator_sha256'],
          'wrong cpmsim')
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        (work/'disks').mkdir()
        tree = work/'checkout'
        distribution.stage_sources(tree)
        reference = build(tree, args.assembler, False)
        candidate = build(tree, args.assembler, True)
        check(candidate['rsx/NDR.RSX'] == reference['rsx/NDR.RSX'], 'provider changed')
        regressions = {}
        env = os.environ.copy()
        env.pop('BETTERCPM_BUILD_CONTEXT', None)
        for test in ('tools/test_ccp.py', 'tools/test_ndr.py'):
            result = subprocess.run([sys.executable, '-B', test], cwd=tree, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, timeout=120)
            check(result.returncode == 0, f'{test} failed: {result.stdout[-1200:]}')
            regressions[test] = 'PASS'
        checked = checked_ccp(tree, args.assembler)
        # Record the exact four expanded client inputs alongside the originals.
        private_inputs = {name: digest((tree/name).read_bytes()) for name in (
            'src/ccp/ndr.inc', 'src/utilities/common/ndr-client.inc',
            'src/utilities/path.mac', 'src/utilities/ndr.mac')}
        layout = common.Layout(work, args, False)
        provider = ndr.provider_image(work, args, 0x3000)
        resolver = ndr.src('system/rsxresol.mac').replace('        INCLUDE layout.inc',
            'LY_SYS EQU 03800H\nLY_BDOS EQU 5\nLY_RSX EQU 03000H')
        resolver = resolver.replace('        CSEG', '        ASEG').replace(
            '        .PHASE  RRBASE', '        ORG RRBASE').replace('        .DEPHASE', '')
        rr = assemble(work, args.assembler, 'resolve', resolver, 0x3000)
        check(len(rr[0]) <= 0x800, 'resolver overlap')
        runs = []
        for name in CLIENTS:
            client = client_image(tree, name)
            for abi in (1, 2):
                for split in (0xC000, 0x8000):
                    runs.append(run(work, args, layout, name, client, rr, provider, abi, split))
        if args.work:
            check(not args.work.exists(), 'choose a new --work directory')
            shutil.copytree(tree, args.work)
    files = [Path(common.__file__), Path(calls.__file__), baseline, Path(__file__).resolve(),
             *(ROOT/test for test in regressions),
             Path(ndr.__file__), *sorted(DATA.glob('*.inc')),
             DATA/'probe.mac', *sorted(ndr.DATA.glob('*.mac')), common.DATA/'gates.mac']
    files.extend(ROOT/'src'/f for f in (*ndr.FILES, 'ccp/ccp.mac', 'utilities/path.mac',
                                       'utilities/ndr.mac', 'utilities/help.mac', 'utilities/help/help-args.inc'))
    print(json.dumps(dict(scope='Full client images, focused NDR entry points, isolated polling OS',
                          assembler_sha256=digest(args.assembler.read_bytes()),
                          simulator_sha256=digest(args.simulator.read_bytes()),
                          sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in files},
                          candidate_inputs=private_inputs, reference=reference, candidate=candidate,
                          checked_ccp=checked, regressions=regressions, runs=runs), indent=2))


if __name__ == '__main__':
    main()
