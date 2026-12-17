#!/usr/bin/env python3
"""Build the cpmsim Banked command profile and separately installable shells."""
import argparse
from functools import partial
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import struct
import build_banked as base

BANK = base.BANK
PD2 = 0x72f4
BASE = 0x1e00
SIZE = base.CCP_COUNT * 128
OFFSET = base.CCP_RECORD * 128


def package(code):
    if len(code) > SIZE - 2:
        raise ValueError(f'CCP exceeds slot by {len(code)-SIZE+2} bytes')
    body = code.ljust(SIZE - 2, b'\0')
    return body + struct.pack('>H', base.crc(body))


def install(disk, image):
    if len(image) != SIZE or base.crc(image) or image[9:13] != b'BCP1':
        raise ValueError('invalid CCP package')
    for i in (0, 3, 6):
        target = int.from_bytes(image[i+1:i+3], 'little')
        if image[i] != 0xc3 or not BASE <= target < BASE + SIZE - 2:
            raise ValueError('invalid CCP entry')
    if b'$' not in image[13:35] or b'$' not in image[35:50]:
        raise ValueError('unterminated loader messages')
    if len(disk) != base.install_banked.SIZE or disk[OFFSET+9:OFFSET+13] != image[9:13]:
        raise ValueError('incompatible boot disk')
    return disk[:OFFSET] + image + disk[OFFSET+SIZE:]


class Builder(base.Builder):
    pd2 = PD2

    def __init__(self, *args, demo, alternate=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.demo = demo
        self.alternate = alternate
        self.ansi = {}

    def map_tag(self, end):
        # A separate CRC protects the command slot. Saved media bindings
        # must continue to identify the same installation after replacement.
        return sha256(b'BCPM command map v1\0' + self.disk[128:OFFSET] +
                      self.disk[OFFSET+SIZE:end]).digest()[:16]

    def build(self, abi, split, *args, **kwargs):
        self.reference = self.demo / f'abi{abi}' / f'{split:04X}' / 'driveb.dsk'
        report = super().build(abi, split, *args, **kwargs)
        report['session'] = [(PD2-576, 588, 'Bank 0 history, MCL, VAR and header')]
        report['shell'] = dict(name='mini' if self.alternate else 'default', used=self.used,
                               stack=self.stack, top=self.top, package_bytes=SIZE)
        report['symbols']['ccp'].update(CCP_STACK=self.stack, CCP_STKTOP=self.top)
        return report

    def assemble(self, name, origin, source=None, includes=None, **links):
        # Keep the earlier reference builds reproducible. These substitutions
        # are confined to the new private bank layout and CONFIG personality.
        if name == 'gates':
            source = (BANK / 'gates.mac').read_text().replace('CBSP    EQU 07200H', 'CBSP    EQU 017F4H')
        if name == 'bios':
            code, labels = super().assemble(name, origin, source, includes, **links)
            self.monitor_slot = labels['MP_MON']
            return code, labels
        if name == 'ansi':
            code, labels = super().assemble(name, origin, source, includes, **links)
            self.ansi = base.select(labels, 'D_ENTRY D_TCAP')
            return code, labels
        if name == 'info':
            includes['info-commands.inc'] = """
        DB 'VAR TAG=Lab then PROMPT $D$U$N $[TAG]>',13,10
        DB 'NDR /LOAD B0:WORK.NDR then PATH LAB: DEV: TOOLS:',13,10
        DB 'Try WHO, SUBMIT ASK, BIG, STAT MEM, CONFIG /SHOW or EXIT.',13,10,'$'
"""
        if name == 'console':
            links.update(MP_MON=self.monitor_slot, HASANSI=int(self.monitor), **self.ansi)
            source = (BANK / 'console.mac').read_text().replace('cpmsim random I/O', 'cpmsim commands')
            source = source.replace('Try RANDOM, BIG, STAT MEM or EXIT.', 'B0:EXIT halts cpmsim.')
            source = source.replace(
                '        LD HL,0\n        LD (PD2+6),HL', '        LD HL,128\n        LD (PD2+6),HL\n        LD HL,256'
            ).replace('PD2-192', 'PD2-576').replace('        END\n', '        INCLUDE session.inc\n        END\n')
        if name == 'public-bdos':
            source = (BANK / 'public-bdos.mac').read_text().replace('        JP Z,DRIVEQUERY', '        JP Z,04E80H')
        if name == 'config-show':
            source = (BANK / 'config-show.mac').read_text().replace(
                "HELP:   DB 'CONFIG /SHOW", "HELP:   DB 'CONFIG /PROMPT [template]',13,10\n        DB 'CONFIG /SHOW")
            includes['config-save.inc'] = (BANK / 'config-save.inc').read_text().replace(
                'SAVE:   LD DE,SAVEOPT', 'SAVE:   LD DE,POPT\n        CALL WORD\n        JP Z,PSAVE\n        LD DE,SAVEOPT'
            ) + (BANK / 'config-prompt.inc').read_text()
        data, labels = super().assemble(name, origin, source, includes, **links)
        if name == 'console' and (labels['SESSION'], labels['PSTYLE']) != (0x4e80, 0x4ec0):
            raise ValueError('session service entry moved')
        if name == 'gates' and labels['CBSP'] != 0x17f4:
            raise ValueError('callback stack overlaps command data')
        return data, labels

    def ccp(self):
        if self.alternate:
            return self.shell('mini', {}, {})
        return super().ccp()

    def link_ccp(self, includes):
        links = dict(CCPBASE=BASE, BCSTDISK=base.position(base.STARTUP), RAWREAD=0x1180, SKIPCMD=base.SKIP_CMD)
        includes['layout.inc'] = includes['layout.inc'].replace('EQU     LY_SYS-12', f'EQU     {PD2}')
        entry = includes['entry.inc'].replace('        CALL    CPX_INITIALIZE', '        CALL P_COLD')
        entry = entry.replace('        CALL    CCP_RESTART', '        CALL    CPX_INITIALIZE\n        CALL    CCP_RESTART')
        includes['entry.inc'] = entry.replace('        CALL    CCP_INPUTPROMPT', '        CALL P_RENDER\n        CALL    CCP_INPUTPROMPT', 1)
        commands = includes['commands.inc']
        includes['commands.inc'] = commands[:commands.index('CCP_DUPROMPT:')] + commands[commands.index('CCP_READLN:'):]
        includes['workspace.inc'] = includes['workspace.inc'].split('V_EXPBUF:')[0] + """
V_EDIT EQU 01C00H
V_EXPBUF EQU V_EDIT
CCP_STACK EQU 07000H
CCP_STKTOP EQU 070B0H
"""
        return self.shell('ccp', includes, links)

    def shell(self, name, includes, links):
        if name == 'ccp':
            source = (BANK / 'ccp.mac').read_text().replace('        INCLUDE entry.inc',
                '        INCLUDE shell-header.inc\n        INCLUDE entry.inc')
            source = source[:source.index('CN_PROMPT:')] + """
        INCLUDE prompt.inc
        INCLUDE workspace.inc
        END
"""
        else:
            source = (BANK / 'mini.mac').read_text()
        code, labels = super().assemble(name, BASE, source, includes, **links)
        if name == 'ccp' and (labels['LY_PD2'] != PD2 or labels['CCP_STKTOP'] > PD2-579):
            raise ValueError('private CCP stack overlaps session data')
        self.used = len(code)
        self.stack, self.top = labels['CCP_STACK'], labels['CCP_STKTOP']
        image = package(code)
        labels.update(CCP_ENTRY=BASE, CCP_BOOTCMD=BASE+3, CS_CANCEL=BASE+6,
                      CCP_MTOOBIG=BASE+13, CCP_MREAD=BASE+35, CCP_STKTOP=0x4000)
        self.store('ccp', OFFSET, image, SIZE)
        install(self.disk, image)
        return labels, base.crc(image)

    def data_disk(self, *, stat=None):
        super().data_disk(stat=stat)
        disk = self.work / 'driveb.dsk'

        def copy(*files):
            subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', *files], cwd=self.work, check=True)

        def put(name, content):
            (self.work / 'seed').write_bytes(content)
            copy(disk, 'seed', name)

        put('0:ENV.COM', self.assemble('env', 0x100)[0])
        clients = ('BIG', 'XL', 'HELLO', 'ASK', 'XSUB', 'NDR', 'PATH', 'RANDOM')
        for name in [f'0:{cmd}.COM' for cmd in clients] + ['0:WORK.NDR', '1:WHO.COM', '2:WHO.COM']:
            copy(self.reference, name, 'client')
            copy(disk, 'client', name)
        put('31:ASK.SUB', b'XSUB\r\nASK\r\nfrom batch\r\nprice $$5\r\nBIG\r\nWHO\r\n\x1a')
        return disk.read_bytes()


def build(profile, assembler, output, demo, monitor='basic', alternate=False, media='2=MMF055,3=MMI008,14=MMF055'):
    factory = partial(Builder, demo=demo.resolve(), alternate=alternate)
    base.build_set(profile, assembler, output, recovery=monitor, separate_mapper=True,
                   drive_map=base.LETTERS, saved_media=media, builder_type=factory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    make = commands.add_parser('build')
    make.add_argument('profile', type=Path)
    make.add_argument('--demo', type=Path, required=True)
    make.add_argument('--output', type=Path, required=True)
    make.add_argument('--monitor', choices=base.RECOVERY_VARIANTS, default='basic')
    make.add_argument('--media', default='2=MMF055,3=MMI008,14=MMF055')
    make.add_argument('--mini', action='store_true')
    make.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    for action in ('extract', 'install'):
        cmd = commands.add_parser(action)
        cmd.add_argument('disk', type=Path)
        if action == 'install':
            cmd.add_argument('package', type=Path)
        cmd.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.action == 'build':
        build(args.profile, args.assembler.resolve(), args.output, args.demo, args.monitor, args.mini, args.media)
        return
    disk = args.disk.read_bytes()
    if args.action == 'extract':
        result = disk[OFFSET:OFFSET+SIZE]
        install(disk, result)
    else:
        result = install(disk, args.package.read_bytes())
    with args.output.open('xb') as stream:
        stream.write(result)


if __name__ == '__main__':
    main()
