#!/usr/bin/env python3
"""Drive the shared banked CCP through the cpmsim console and disposable disks."""
import argparse
import json
import os
from pathlib import Path
import pty
import select
import shlex
import shutil
import struct
import subprocess
import tempfile
import time
import tty

import banked_console_apps as apps
import banked_console_copy as copies
import banked_console_mem as mem
import banked_console_move as moves
import banked_console_stat as stats
import check_banked_ccp as launch
import check_banked_ccp_files as commands
import check_banked_files as fs
from build_z80pack_image import symbols
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_files import RECORD, crc, equates, replace
from system_layout import expand_layout

DATA = ROOT/'docs/engineering/evidence/2.0-console'
WORKER = 0x5900
CONSOLE = 0x4c00
SYSTEM = ROOT/'src/system'


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


class Interactive:
    """Link the shared drivers to the private BIOS and retained CCP."""

    @staticmethod
    def bios():
        bios = fs.BIOS.read_text()
        platform = (fs.PLATFORM/'biosplat.inc').read_text()
        source = (fs.DATA/'bios.mac').read_text()
        table = between(bios, 'BIOS: ', '  ; BetterCP/M-private platform vector')
        table = table.replace('JP      BIOBOOT', 'JP      IOFAIL').replace('JP      BIOWBOOT', 'JP      04C0FH')
        table = table.replace('JP      LY_DISK+6', 'JP      SELECT')
        table += '''        REPT 5
        JP IOFAIL
        ENDM
        JP MC_CALL
        JP MC_RAW
        JP MC_BASE
'''
        source = replace(source, '        REPT 9', 'SELECT:', table)
        services = ['BIO_ZERO: XOR A\n        RET',
                    between(bios, 'MH_OUT:', 'BIOHOME:'), between(bios, 'BIOLSTST:', 'BIOSECTR:'),
                    between(bios, 'MC_BASE:', 'BIO_DRIVE:'), between(bios, 'MC_RAW:', 'MP_MON_END:'),
                    between(platform, 'PL_CONST:', '        IF BP_CHECKED EQ 1')]
        source = source.replace('        END\n', '\n'.join(services)+'\n        END\n')
        return equates(PL_IMSAI=0, BP_CHECKED=1)+source

    @staticmethod
    def kernel(src):
        # Use the actual file stream for the readback check. Every command
        # can occupy the top record, so the cold sentinel is single-use.
        src = replace(src, "START:  LD A,'['", "        LD A,1", 'START:')
        src = replace(src, 'READY:  OUT (1),A', '        JP INSTALLCCP', 'READY:')
        for letter in ('I', 'W'):
            marker = f"        LD A,'{letter}'\n        OUT (1),A"
            check(src.count(marker) == 1, 'diagnostic drift')
            src = src.replace(marker, '')
        src = replace(src, 'OVERSIZE:', 'BADCOM:', "OVERSIZE: LD A,'O'\n        JP CMDERROR")
        src = src.replace('        CP 25\n        JP Z,UB_ENTRY', '''        CP 1
        JP Z,UB_ENTRY
        CP 6
        JP Z,UB_ENTRY
        CP 9
        JP Z,04C0CH
        CP 10
        JP Z,04C18H
        CP 11
        JP Z,UB_ENTRY
        CP 14
        JP Z,SELECTB
        CP 0F3H                     ; private console fixture only
        JP Z,0540H
        CP 24
        JP Z,UB_ENTRY
        CP 27
        JP Z,UB_ENTRY
        CP 28
        JP Z,UB_ENTRY
        CP 29
        JP Z,UB_ENTRY
        CP 31
        JP Z,UB_ENTRY
        CP 25
        JP Z,UB_ENTRY''')
        src = replace(src, 'CONSOLE:', '; A damaged candidate', '''CONSOLE: JP UB_ENTRY
SELECTB:
        LD A,E
        CP 1
        JP Z,UB_ENTRY
        LD HL,255
        LD A,L
        LD B,H
        RET''')
        return src.replace('        JP Z,DONE', '        JP Z,WARM')

    @staticmethod
    def loader(src):
        src = replace(src, '        LD HL,FIRSTCMD', '; CL_NEXT owns',
                      '        JP 04C00H\nRESUME: JP 04C03H')
        src = replace(src, 'FIRSTCMD:', '        END\n', '')
        src = replace(src, 'REJECTEDCOM:', 'RESTUSER:', 'REJECTEDCOM: JP 04C15H')
        src = replace(src, 'RESTORE:', 'COMTRANSFER:', '')
        src = replace(src, '; Optional one-shot', 'BADFILE:', '''NEXTREC: JP CL_NEXT
IOABORT: JP 04C0FH''')
        src = src.replace('LOAD:   LD SP,07400H', '''LOAD:   LD SP,07400H
        LD HL,0FFFFH
        LD (COMCRC),HL''')
        # A nonlocal abort from the application must revoke its grants
        # through warm boot. CLEAN reinstates the editor's cancel vector.
        src = src.replace('COMTRANSFER:', '''COMTRANSFER:
        LD HL,WARM
        LD (1),HL''')
        return src.replace('COPYREC:\n', 'COPYREC:\n        CALL 04C12H\n')


def worker(work, args, ly):
    # PW_BASE is the stable call table in the CCP. The actual worker
    # executes elsewhere. MC_INSTALL computes its delta from the call table.
    layout = equates(**{k: ly[k] for k in ('LY_SYS', 'LY_BDOS', 'LY_BIOS', 'LY_EXT')},
                     LY_PD2=ly['LY_SYS']-12, LY_HIST=ly['LY_HIST'], PW_BASE=0x1700,
                     PL_IMSAI=0, RX_BASE=ly['LY_EXT']+0xa3, RX_STACK=ly['LY_EXT']+0x65,
                     BP_CHECKED=1)
    runtime = (SYSTEM/'mcl-worker.inc').read_text()

    def build_runtime(base):
        text = layout+f'        ASEG\n        ORG {base}\n'+runtime+'\n        END\n'
        return assemble(work, args.assembler, 'runtime', text, base)[0]

    raw = build_runtime(0x3000)
    meta = json.loads((args.workspace/'build/pds/mcl-runtime.json').read_text())
    check(len(raw) == meta['size'] and raw[-19:] == bytes(19), 'MCL cache drift')
    error = symbols(work/'runtime.lst')['MC_PDSMSG']-0x3000
    source = (SYSTEM/'pds-worker.mac').read_text().replace('        INCLUDE layout.inc', layout)
    source = source.replace('        INCLUDE profile.inc', '')
    source = source.replace('        ORG PW_BASE', f'        ORG {WORKER}')
    source = equates(MC_SIZE=len(raw)-19, MC_ERROR=error)+expand_layout(source)

    def make(data):
        text = source.replace('; @mcl-runtime@', fs.mutations.directives(data[:-19]))
        return assemble(work, args.assembler, 'pds', text, WORKER)

    _, labels = make(raw)
    origin = labels['MC_SOURCE']
    relocated = build_runtime(origin)
    delta = origin-0x3000
    expected = bytearray(raw)
    for off in meta['fixups']:
        value = struct.unpack_from('<H', raw, off)[0]
        struct.pack_into('<H', expected, off, (value+delta)&65535)
    check(expected == relocated, 'MCL relocation mismatch')
    return make(relocated)


def build(work, args, layout, item, linked, split, *, faults=False, profile=Interactive):
    ly, _, ccp, _, ub = linked
    disk, p, sizes, end, _, _ = commands.prepare(work, args, layout, item, linked, split, profile=profile)
    check(ly['LY_SYS'] == 0x1800 and ly['LY_EXT'] == 0x6d8f and ly['LY_BIOS'] == 0x600,
          'private map drift')
    check(fs.recipes.POOL+sizes['pool'] <= WORKER, 'catalog overlaps PDS worker')
    code, pw = worker(work, args, ly)
    check(code[:21:3] == bytes([0xc3])*7, 'worker table drift')
    commands.put(disk, WORKER, code, ly['LY_BDOS'])
    commands.put(disk, 0x1700, b''.join(launch.jump(WORKER+i) for i in range(0, 21, 3)), 0x1731)
    check(0x1400+sizes['resolver'] <= 0x1700, 'resolver overlap')
    commands.put(disk, ly['LY_EXT'], launch.jump(CONSOLE+6)+launch.jump(CONSOLE+9), 0x6df4)
    links = dict(p, MONBASE=ly['LY_BIOS']+72, MONCALL=ly['LY_BIOS']+66,
                 PD2=ly['LY_SYS']-12, COMPOSE=pw['PW_COMPOSE'], PDSWARM=pw['PW_WARM'],
                 UB_LISTE=ub['UB_LISTE'])
    links.update({k: ccp[k] for k in ('CCP_BOOTCMD', 'CCP_MTOOBIG', 'CCP_MREAD')})
    source = (DATA/'console.mac').read_text()
    if profile is not Interactive:
        source = profile.console(source)
    source = equates(**links)+source
    support, labels = assemble(work, args.assembler, 'console', source, CONSOLE)
    check(ly['LY_BUF']+RECORD <= CONSOLE, 'console overlaps loader buffer')
    check(labels['LINEBUF']+257 <= 0x5000, 'private input workspace')
    commands.put(disk, CONSOLE, support, labels['LINEBUF'])
    sizes.update(console=len(support), input_buffer=257, pds=len(code), calls=21)
    entries = ('STARTCCP', 'AGAIN', 'PRIVATE', 'LOGIN', 'USERPRINT',
               'CANCEL', 'CHECKSUM', 'REFUSED', 'USERLINE')
    for i, name in enumerate(entries):
        check(support[i*3:i*3+3] == launch.jump(labels[name]), 'console entry drift')
    struct.pack_into('<HHHBBH', disk, p['RECORDS']-RECORD, 0, 0, fs.position(end-p['PROVCOUNT']), 0, 1, 0)
    if faults:
        moves.inject(work, args, disk, ub, (DATA/'movefault.mac').read_text(), 0x4600+sizes['files'])
    if profile is not Interactive:
        profile.install(disk, sizes)
    tag = mem.install(work, args, disk, p, sizes)
    first, _ = fs.boot.build(work, args, 'first.mac', 0, CORELEN=commands.CORELEN,
                            CORECRC=crc(disk[RECORD:RECORD+commands.CORELEN]))
    check(len(first) <= RECORD and len(disk) == fs.boot.DISKSIZE, 'boot image size')
    disk[:len(first)] = first
    return disk, sizes, tag


def media(work, args, split, case, *, additions=()):
    # Keep the state-dependent diagnostic pair off the hands-on disk.
    com, warm, fault = b'', None, 'missing'
    if case in ('gap', 'service'):
        fault = 'gap' if case == 'gap' else 'initializer'
        clients = [commands.client(work, args, second, split, 496, True, 'JP 0', None, False)
                   for second in (False, True)]
        com = fs.program(clients[0], 496, split)
        warm = clients[1].ljust((len(clients[1])+127)//128*128, b'\0')
    hello, _ = assemble(work, args.assembler, 'hello', (DATA/'hello.mac').read_text(), 256)
    # EXIT.COM unlocks cpmsim's control port and requests a clean halt.
    stop = bytes.fromhex('3e aa d3 a0 3e 80 d3 a0 76')
    code, _ = assemble(work, args.assembler, 'big', (DATA/'big.mac').read_text(), 256)
    check(max(len(code), len(hello)) <= RECORD, 'fixture COM too long')
    big = bytearray(62*1024)
    big[:len(code)] = code
    big[0x7eff:0x7f01] = b'\x7f\x80'
    big[0xbeff:0xbf01] = b'\xbf\xc0'
    big[-4:] = bytes.fromhex('3e a7 c9 5a')
    extra = [(1, b'HELLO   COM', 5, hello.ljust(RECORD, b'\0')),
             (3, b'EXIT    COM', 7, stop.ljust(RECORD, b'\0')),
             (5, b'BIG     COM', 66, big),
             (7, b'XL      COM', 65, big+bytes(RECORD))]
    if case in ('stack', 'stack-guard', 'ndr-guard'):
        source = equates(INITSP=commands.INITSP)+(DATA/'edge.mac').read_text()
        code, _ = assemble(work, args.assembler, 'edge', source, 256)
        check(len(code) <= args.fmt.block_bytes, 'EDGE.COM exceeds one block')
        extra.append((2, b'EDGE    COM', 3, code.ljust((len(code)+127)//128*128, b'\0')))
    if case == 'attributes':
        code, _ = assemble(work, args.assembler, 'attr', (DATA/'attr.mac').read_text(), 256)
        extra.append((2, b'ATTR    COM', 3, code.ljust(2*RECORD, b'\0')))
        vol, _ = assemble(work, args.assembler, 'vol', (DATA/'vol.mac').read_text(), 256)
        check(len(vol) <= RECORD, 'VOL.COM too large')
        extra.append((4, b'VOL     COM', 9, vol.ljust(RECORD, b'\0')))
    # Keep the earlier COPY and MOVE disks unchanged for full-image comparisons.
    demo = case in ('demo', 'stat', 'memory', 'stale')
    if demo:
        stat = stats.program(work) if case == 'stat' else mem.program(work, case == 'stale')
        extra.append((17, b'STAT    COM', 53, stat))
    if case == 'stale':
        extra.append((2, b'MAPTEST COM', 3, (work/'mem-bin/maptest.com').read_bytes()))
    with_move = demo or case in ('move', 'move-faults')
    if with_move:
        extra.append((16, b'MOVE    COM', 45, moves.program(work)))
    if with_move or case == 'copy':
        extra.append((15, b'COPY    COM', 29, copies.program(work)))
    if with_move or case in ('copy', 'applications'):
        extra.extend(apps.programs(work, args, case == 'applications'))
    if case == 'applications':
        extra.append(apps.scan_program(work, args, extra))
    extra.extend(additions)
    _, raw = fs.media(work, args.fmt, com, fault, None, warm=warm, extra=extra)
    return raw


def setup(work, args, provider='STATEFUL'):
    (work/'disks').mkdir()
    for drive in 'cd':
        (work/f'disks/drive{drive}.dsk').write_bytes(bytes(fs.boot.DISKSIZE))
    layout = fs.common.Layout(work, args, False)
    modules, _ = fs.model.layouts(args.workspace)
    pinned = json.loads((fs.integrity.DATA/'results.json').read_text())
    item = fs.recipes.compile_item(work, args, modules[provider], pinned['modules'][provider])
    linked = launch.link(work, args, True)
    return layout, item, linked


def prompt(user=31):
    mark = f'B{user}> '.encode()
    return b'\r\n'+mark+b'\r'+mark+b'_ \r'+mark


def exercise(proc, master, case, banked, transfer=None, split=None, scenario=None):
    """Wait for the editor's complete redraw before sending the next keys."""
    transcript = bytearray()
    steps = []
    map_output = None

    def exchange(keys, suffix, marker=None):
        check(os.write(master, keys) == len(keys), 'short tty write')
        deadline = time.monotonic()+8
        buff = bytearray()
        while (marker or suffix) not in buff and time.monotonic() < deadline:
            if select.select([master], [], [], 0.1)[0]:
                chunk = os.read(master, 8192)
                if not chunk:
                    break
                buff.extend(chunk)
                if len(buff) > 65536:
                    break
            elif proc.poll() is not None:
                break
        check(suffix in buff if marker else buff.endswith(suffix),
              f'{case} {keys!r}: expected {suffix!r}, got {bytes(buff[-220:])!r}')
        # Exclude simulator banner and host performance counters.
        if not keys:
            buff = buff[buff.index(suffix):]
        if marker:
            buff = buff[:buff.index(marker)+len(marker)]
        transcript.extend(buff)
        if keys:
            steps.append(keys.decode('ascii'))
        return bytes(buff)

    if scenario:
        scenario.exercise(exchange)
        check(proc.wait(timeout=5) == 0, 'cpmsim exit status')
        return steps, digest(transcript), None, {}

    def line(keys, reply=b'', user=31):
        exchange(keys+b'\r', b' \r\n'+reply+prompt(user))

    if banked:
        exchange(b'', b'BetterCP/M Banked 1.0   cpmsim console trial\r\n'
                      b'Try STAT MEM, DIR B0:, BIG or EXIT. B0: COPY, MOVE, DUMP.\r\n'+prompt())
    else:
        exchange(b'', b'\r\nA0> \rA0> _ \rA0> ')
    comparison = None
    if transfer:
        comparison = transfer.exercise(exchange, prompt(0), banked)
        if case == 'stat' and banked:
            line(b'stat mem', b'Private utility build mismatch.\r\n', user=0)
            line(b'big', b'62 KiB COM passed\r\n', user=0)
        if case == 'memory':
            if banked:
                map_output = mem.expected(split)
                line(b'stat mem', map_output, user=0)
                line(b'big', b'62 KiB COM passed\r\n', user=0)
                line(b'stat mem', map_output, user=0)
            else:
                line(b'stat mem', mem.REFUSED, user=0)
    elif case == 'stale':
        line(b'maptest', b'Map bounds OK\r\n')
        line(b'stat mem', mem.REFUSED)
        line(b'big', b'62 KiB COM passed\r\n')
    elif case == 'applications':
        comparison = apps.exercise(exchange, prompt(0), banked)
    elif case == 'attributes':
        line(b'B0:', user=0)
        line(b'vol', b'\r\nDisk R/O\r\n', user=0)
        line(b'attr', b'Attributes OK\r\n', user=0)
        line(b'big', b'62 KiB COM passed\r\n', user=0)
    elif case in ('stack-guard', 'ndr-guard'):
        # Require the diagnostic immediately on warm return, with no prompt.
        if case == 'stack-guard':
            cmd, reply = b'edge g', b'Guard touched\r\nENTRY STACK GUARD'
        else:
            cmd, reply = b'edge n', b'View touched\r\nNDR GUARD'
        exchange(cmd+b'\r', cmd+b' \r\n'+reply+b'!]\r\nSystem halted', b'System halted')
    elif case == 'stack':
        for mode, message in ((b'r', b'Entry RET'), (b's', b'Own RET'),
                              (b'z', b'Entry BDOS 0'), (b'w', b'Own JP 0')):
            line(b'edge '+mode, message+b'\r\n')
            line(b'big', b'62 KiB COM passed\r\n')
        # Recall and repeat the full-size COM after the nonlocal return.
        exchange(b'\x0b\r', b'\rB31> big_ \rB31> big\rB31> big \r\n62 KiB COM passed\r\n'+prompt())
    elif case == 'service':
        first = b'b0:probe b:one.txt two.dat'
        line(first, b'TDL1HR2')
        exchange(b'\x0b', b'\rB31> '+first+b'_ \rB31> '+first)
        exchange(b'\x18', b'\rB31> _'+b' '*(len(first)+1)+b'\rB31> ')
        line(b'b0:return', b'AVL3')
    elif case == 'gap':
        line(b'probe', b'\r\nREAD ERROR\r\n')
        line(b'hello', b'Hello from disk\r\n')
    else:
        line(b'dir b0:', apps.listing(False))
        line(b'hello demo.txt', b'Hello DEMO.TXT\r\n')
        exchange(b'\x0b\r', b'\rB31> hello demo.txt_ \rB31> hello demo.txt'
                 b'\rB31> hello demo.txt \r\nHello DEMO.TXT\r\n'+prompt())
        line(b'hellp\x08o', b'Hello from disk\r\n')
        line(b'B0:', user=0)
        line(b'dir', apps.listing(False), user=0)
        line(b'hello', b'Hello from disk\r\n', user=0)
        line(b'B31:')
        line(b'missing', b'\n?')
        exchange(b'\x03', b'^C\r\n'+prompt())
        line(b'bIg', b'62 KiB COM passed\r\n')
        line(b'b0:xl', b'\r\nFILE WILL NOT FIT\r\n')
        line(b'big', b'62 KiB COM passed\r\n')
    if case not in ('stack-guard', 'ndr-guard'):
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')
    check(proc.wait(timeout=5) == 0, 'cpmsim exit status')
    # Keep the original trace hash. Compare splits again with only the two
    # independently verified, split-specific MEM reports removed.
    details = {}
    if map_output:
        check(transcript.count(map_output) == 2, 'missing memory reports')
        details['outside_map_sha256'] = digest(transcript.replace(map_output, b''))
        details['memory_map'] = map_output.decode('ascii').strip().splitlines()
    return steps, digest(transcript), comparison, details


def run_console(work, args, split, case, transfer=None, scenario=None):
    master, slave = pty.openpty()
    try:
        tty.setraw(slave)
        with subprocess.Popen([args.simulator, '-z', '-m', '00', '-d', 'disks'], cwd=work,
                              stdin=slave, stdout=slave, stderr=slave) as proc:
            try:
                keys, trace, comparison, details = exercise(
                    proc, master, case, bool(split), transfer, split, scenario)
            finally:
                if proc.poll() is None:
                    proc.kill()
    finally:
        os.close(master)
        os.close(slave)
    return keys, trace, comparison, details


def trial(work, args, disk, split, case, *, scenario=None):
    drivea = work/'disks/drivea.dsk'
    driveb = work/'disks/driveb.dsk'
    drivea.write_bytes(disk)
    before = media(work, args, split, case, additions=scenario.extra if scenario else ())
    trial_class = {'copy': copies.CopyTrial, 'move': moves.MoveTrial,
                   'move-faults': moves.MoveFaultTrial, 'stat': stats.StatTrial,
                   'memory': stats.StatTrial}.get(case)
    transfer = trial_class(driveb, args.fmt) if trial_class else None
    keys, trace, comparison, details = run_console(work, args, split, case, transfer, scenario)
    target = bytearray(before)
    if case == 'service':
        offset = before.index(fs.TEST)
        target[offset:offset+RECORD] = bytes(range(255, 127, -1))
    if case == 'attributes':
        # Each XL extent must change exactly three high bits and nothing else.
        for slot in (7, 8):
            track, logical = divmod(args.fmt.reserved_records+slot//4, args.fmt.spt)
            pos = track*args.fmt.raw_track_bytes+args.fmt.raw_record_map()[logical]*RECORD+(slot%4)*32
            check(target[pos+1:pos+12] == b'XL      COM', 'XL directory placement')
            for i in (9, 10, 11):
                target[pos+i] |= 0x80
    if transfer:
        target = transfer.image
    after = driveb.read_bytes()
    check(drivea.read_bytes() == disk and after == target, 'unexpected disk changes')
    if args.export and case in ('demo', 'copy', 'move', 'stat'):
        out = args.export/(f'{split:04X}' if split else 'Standard')
        out.mkdir(exist_ok=True)
        # fsck.cpm's 2.2 profile rejects user 31. Offer the same geometry
        # with a 32-user directory policy for the cross-user results.
        base = fs.diskdefs(args.fmt)
        extended = base.replace('diskdef banked\n', 'diskdef banked32\n').replace('os 2.2', 'os p2dos')
        (out/'diskdefs').write_text(base+'\n'+extended)
        if transfer:
            (out/f'{case}-result.dsk').write_bytes(after)
        else:
            (out/'drivea.dsk').write_bytes(disk)
            (out/'driveb.dsk').write_bytes(before)
    return dict(split=f'{split:04X}' if split else 'Standard', case=case, keys=keys,
                transcript_sha256=trace, **({'comparison_sha256': comparison} if comparison else {}),
                **({'checkpoints': transfer.steps} if transfer else {}),
                **details,
                boot_sha256=digest(disk), before_sha256=digest(before), after_sha256=digest(after),
                changed_bytes=sum(x != y for x, y in zip(before, after)))


def launcher(args):
    run = args.export/'Run-Banked-Console.command'
    run.write_text('''#!/bin/sh
set -eu
cd "$(dirname "$0")"
split=${1:-8000}
case "$split" in 8000|C000) ;; *) echo "Choose 8000 or C000" >&2; exit 2 ;; esac
work=$(mktemp -d "${TMPDIR:-/tmp}/banked.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work/disks"
cp "$split/drivea.dsk" "$split/driveb.dsk" "$work/disks/"
cd "$work"
'''+shlex.quote(str(args.simulator))+' -z -m 00 -d disks\n')
    run.chmod(0o755)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--simulator', type=Path, required=True)
    parser.add_argument('--export', type=Path, help='new directory for the demo disks and launcher')
    args = parser.parse_args()
    if not args.assembler:
        parser.error('specify --assembler or put z80asm on PATH')
    args.workspace = args.workspace.resolve()
    args.fmt = fs.fdf_format.select_fdf(fs.CATALOG, fs.boot.CCS)
    proofs = [folder/'results.json' for folder in (fs.DATA, launch.DATA, commands.DATA)]
    inputs = [json.loads(path.read_text()) for path in proofs]
    filesystem, _, baseline = inputs
    for proof in inputs:
        for name, expected in proof['sources'].items():
            check(digest((ROOT/name).read_bytes()) == expected, f'rerun prerequisite for {name}')
    for key in ('simulator', 'assembler'):
        path = getattr(args, key).resolve()
        setattr(args, key, path)
        check(digest(path.read_bytes()) == baseline[key+'_sha256'], 'wrong '+key)
    if args.export:
        args.export.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        layout, item, linked = setup(work, args)
        check(digest(layout.common) == filesystem['gateway_template_sha256'],
              'gateway drift')
        check(digest(linked[1]) == baseline['ccp_sha256'], 'CCP drift')
        standard = apps.standard(work, args)
        boots = {s: build(work, args, layout, item, linked, s) for s in mem.SPLITS}
        sizes = boots[0x8000][1]
        check(sizes == boots[0xc000][1], 'different private layouts')
        meminfo = mem.build(work, args, layout, linked, sizes, {s: v[2] for s, v in boots.items()})
        controls = {case: trial(work, args, standard, 0, case)
                    for case in ('applications', 'copy', 'move', 'stat', 'memory')}
        runs = []
        cases = ('service', 'gap', 'demo', 'applications', 'copy', 'attributes', 'move', 'move-faults',
                 'stat', 'memory', 'stale', 'stack', 'stack-guard', 'ndr-guard')
        for split in (0xc000, 0x8000):
            disk = boots[split][0]
            for case in cases:
                boot = disk
                if case == 'move-faults':
                    boot, _, _ = build(work, args, layout, item, linked, split, faults=True)
                result = trial(work, args, boot, split, case)
                if case == 'demo':
                    check(result['before_sha256'] == controls['memory']['before_sha256'], 'STAT demo drift')
                if case == 'move-faults':
                    check(result['before_sha256'] == controls['move']['before_sha256'], 'MOVE diagnostic disk drift')
                if case in controls:
                    for field in ('before_sha256', 'comparison_sha256', 'after_sha256', 'checkpoints'):
                        check(result.get(field) == controls[case].get(field),
                              f'{split:04X} {case}: {field} differs from Standard')
                runs.append(result)
    for left, right in zip(runs[:len(cases)], runs[len(cases):]):
        trace = 'outside_map_sha256' if left['case'] == 'memory' else 'transcript_sha256'
        check(left[trace] == right[trace], f"console {left['case']} output differs between splits")
        for field in ('case', 'checkpoints'):
            check(left.get(field) == right.get(field), f'console {field} differs between splits')
    if args.export:
        launcher(args)
    paths = [Path(__file__).resolve(), Path(copies.__file__).resolve(), Path(moves.__file__).resolve(),
             Path(stats.__file__).resolve(), *mem.SOURCES, *proofs, *apps.SOURCES, DATA/'movefault.mac', DATA/'vol.mac',
             DATA/'console.mac', DATA/'big.mac', DATA/'hello.mac', DATA/'attr.mac', DATA/'edge.mac',
             fs.PLATFORM/'biosplat.inc', fs.BIOS, SYSTEM/'pds-worker.mac', SYSTEM/'mcl-worker.inc',
             SYSTEM/'pds-directory.inc', SYSTEM/'command-record.inc']
    print(json.dumps(dict(scope='Interactive CCP, history and CCS commands, cpmsim polling',
                          sources={str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in paths},
                          ccp_sha256=digest(linked[1]), dir_sha256=apps.DIR_SHA256,
                          copy_sha256=copies.COPY_SHA256, move_sha256=moves.MOVE_SHA256,
                          stat_sha256=stats.STAT_SHA256, banked_stat=meminfo, sizes=sizes,
                          common_bytes=len(layout.common)+launch.STACK,
                          free_common=65536-layout.sym['BOUND']-launch.STACK,
                          simulator_sha256=baseline['simulator_sha256'],
                          assembler_sha256=baseline['assembler_sha256'], control=controls['applications'],
                          copy_control=controls['copy'], move_control=controls['move'],
                          stat_control=controls['stat'], memory_control=controls['memory'], runs=runs), indent=2))


if __name__ == '__main__':
    main()
