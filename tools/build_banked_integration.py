#!/usr/bin/env python3
"""Integrate the Stage 5D command profile and cpmsim character routes."""
from functools import partial
from pathlib import Path
import argparse
import shutil
import subprocess

import build_banked as base
import build_banked_commands as commands


class Builder(commands.Builder):
    def assemble(self, name, origin, source=None, includes=None, **links):
        if name == 'bios':
            chars = includes['character.inc']
            includes['character.inc'] = chars.replace(
                base.section(chars, 'BIOLIST:', 'BIOREADR:'), (base.BANK/'device-list.inc').read_text())
            includes['list.inc'] = """BIOLSTST:
        LD A,(0003H)
        AND 0C0H
        CP 080H
        LD A,0
        RET Z
        DEC A
        RET
"""
        if name == 'console':
            includes['session.inc'] = (base.BANK/'session.inc').read_text().replace(
                '        SUB 056H', '''        CP 044H
        JP Z,0110AH
        CP 045H
        JP Z,0110AH
        SUB 056H''')
            self.component('character-devices', 0x110a, 0x117e, **base.select(links, 'PUBIO WINDOW PUT'))
        return super().assemble(name, origin, source, includes, **links)

    def data_disk(self, *, stat=None):
        super().data_disk(stat=stat)
        self.assemble('dev', 0x100)
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', 'driveb.dsk', 'dev.bin', '0:DEV.COM'],
                       cwd=self.work, check=True)
        return (self.work / 'driveb.dsk').read_bytes()


def build(profile, assembler, output, demo, monitor, media, alternate=False):
    base.build_set(profile, assembler, output, recovery=monitor, separate_mapper=True,
                   drive_map=base.LETTERS, saved_media=media,
                   builder_type=partial(Builder, demo=demo.resolve(), alternate=alternate))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', type=Path)
    parser.add_argument('--demo', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--monitor', choices=base.RECOVERY_VARIANTS, default='basic')
    parser.add_argument('--mini', action='store_true')
    parser.add_argument('--media', default='2=MMF055,3=MMI008,14=MMF055')
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    build(args.profile, args.assembler, args.output, args.demo, args.monitor, args.media, args.mini)
