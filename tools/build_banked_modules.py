#!/usr/bin/env python3
"""Build Stage 6 cpmsim disks without selecting any optional provider."""
import argparse
from functools import partial
from pathlib import Path
import shutil
import subprocess

import build_banked as base
import build_banked_integration as integration

COLD_RECORD = base.SAVED_RECORD + 1
PROJECTION = 0x7400  # After the private boot stack, before the log service.
VAR_RECORD = COLD_RECORD + 1
# The command worker still writes its two-byte RX_BASE at 6E32h.
SWITCH_BASE = base.LAYOUT['LY_EXT'] + 0xa3 + 2
SWITCH_SIZE = 0x6f00 - SWITCH_BASE
VAR_ORIGIN = 0xc000
VAR_SECTORS = 24


def memory_inventory(report):
    """Fixed cpmsim reservations after MMU setup. All ends are exclusive."""
    split = report['split']
    top = 0x10000
    gate = report['common']
    if split not in (0x8000, 0xc000) or not split < gate < top:
        raise ValueError('invalid private or shared boundary')
    # Guest setup requests exactly three banks. A partly used private
    # region is still owned. No firmware is mapped in this full-RAM build.
    owners = ('system', 'application', 'resident services')
    count = len(owners)
    shared = top - split
    private = count * split
    return dict(private_banks=[dict(bank=i, owner=name, start=0, end=split)
                               for i, name in enumerate(owners)],
                firmware_exclusions=[], spare_banks=[], private_bytes=private,
                shared_bytes=shared, ram_bytes=private+shared,
                shared=[dict(owner='application', start=split, end=gate),
                        dict(owner='system reserve', start=gate, end=top)],
                tpa_private=split-0x100, tpa_shared=gate-split)


def kernel():
    code = (base.BANK/'system.mac').read_text()
    # Retire the historical negative replacement fixture and watermark
    # printer to make room for resident admission. Leave earlier builds intact.
    code = code.replace(base.section(code, 'DONE:', 'FINISH:'), '')
    code = code.replace(base.section(code, 'DEPTH:', 'ACTIVE:'), '        INCLUDE rsx-dispatch.inc\n')
    code = code.replace(base.section(code, '; A damaged candidate', 'RESOLVE:'), '')
    code = code.replace('        LD B,18\nCLEAR:', '        LD B,152\nCLEAR:')
    code = code.replace(base.section(code, '        ; Test trap', 'RECHECK:'), '''        LD A,1
        LD (STATE),A
        LD A,16
        CALL ROUTEX
        CALL MONSWITCH+3
        JP NZ,RECOVER
''')
    code = code.replace(base.section(code, '        LD A,(PROFILE)', 'PROVIDER:'), '')
    code = code.replace("        LD A,'C'\nREADY:", '        CALL XCOLD')
    code = code.replace('WARMCOM: JP RESUMECCP', '        CALL RELINK\n        JP RESUMECCP')
    code = code.replace('RECOVER:\n        XOR A', 'RECOVER:\n        CALL REVOKE\n        XOR A')
    code = code.replace('        JR Z,REPLACE', '        JP Z,CHANGE')
    code = code.replace('        JP Z,DIRECT', '''        JP Z,DIRECT
        CP 129
        JR C,OTHER
        CP 136
        JP C,EXTCALL
OTHER:''')
    code = code.replace('        POP HL\n        JP NZ,FAIL\n        LD A,(OPENED)', '''        JR Z,NDRGRANT
        ; Map an exact S1..S7 entry back to its one-based ordinal.
        LD BC,7
        XOR A
XSLOT:  INC A
        CP 8
        JR NC,XDENY
        OR A
        SBC HL,BC
        JR C,XDENY
        JR NZ,XSLOT
        LD (XSELECT),A
        CALL XADDR
        LD (HL),A
        POP HL
        XOR A
        RET
XDENY:  POP HL
        JP REFUSE
NDRGRANT:
        POP HL
        LD A,(OPENED)''')
    return code.replace('PROJECTION: DS 18,0', '''PROJECTION EQU PROJ
XSELECT EQU PROJ+144
XGRANT EQU PROJ+145''').replace('Only the NDR provider is bound in this profile.', 'NDR and optional leaves.')


class Builder(integration.Builder):
    def assemble(self, name, origin, source=None, includes=None, **links):
        if name in ('startup-log', 'stat'):
            includes = dict(includes or {})
            includes['startup-report.inc'] = (base.BANK/'startup-report.inc').read_text().replace(
                'NDR binding lost', 'RSX binding lost')
        if name == 'resolver':
            # One provider per gate, one export per provider in this profile.
            for old, new in (('LD      (HL),4', 'LD      (HL),8'),
                             ('LD      (HL),2', 'LD      (HL),1'),
                             ('CP      5', 'CP      8'), ('CP      3', 'CP      2')):
                if source.count(old) != 1:
                    raise ValueError('review resolver bounds: '+old)
                source = source.replace(old, new)
        if name == 'info' and not self.alternate:
            source = (base.BANK/'info-variables.mac').read_text()
        if name == 'bridge':
            # Cold-only scratch is already covered by the core checksum.
            links.update(SWITCHBASE=SWITCH_BASE, SWITCHSIZE=SWITCH_SIZE)
            source = (base.BANK/'bridge.mac').read_text().replace('        LD A,2', '''        LD HL,02D00H
        LD DE,SWITCHBASE
        LD BC,SWITCHSIZE
        LDIR
        LD HL,02000H
        LD DE,0D100H
        LD BC,0800H
        LDIR
        LD A,2''').replace('        LD HL,07300H', '''        LD HL,0D100H
        LD DE,01000H
        LD BC,0800H
        LDIR
        LD HL,07300H''')
        if name == 'ndr-leaf':
            source = (base.BANK/'ndr-leaf.mac').read_text().replace('        LD A,255\n        RET\nMANAGER:',
                '        LD A,(KIND)\n        JP 01000H\nMANAGER:')
        if name == 'system':
            source = kernel()
            links.update(RSXPOS=base.position(COLD_RECORD), PROJ=PROJECTION, MONSWITCH=SWITCH_BASE)
            self.switch_links = base.select(links, 'STATE GET WINDOW')
        if name == 'monitor-init':
            self.switch_links.update(base.select(links, 'MONIMAGE MONDISK MONRECS MONCRC READ CRC16'))
        if name == 'console':
            self.monitor_switch()
        data, labels = super().assemble(name, origin, source, includes, **links)
        if name == 'bios':
            self.monitor_bios = base.select(labels, 'MC_RAW MC_BASE MP_MON')
        if name == 'ansi':
            self.monitor_ansi = base.select(labels, 'H_RC D_REV D_ACTIVATE D_RESET D_ENTRY D_DESC')
        if name == 'reader':
            self.reader_crc = labels['CRC16']
        if name == 'system':
            self.leaf.update(base.select(labels, 'OPENED GRANT XGRANT RESTART'))
            self.component('rsx-stream', 0x6d98, 0x6df4, **base.select(labels, 'ROUTEX RELINK REFUSE'),
                           **base.select(links, 'GET WINDOW'))
        return data, labels

    def monitor_switch(self):
        if self.monitor:
            a = self.monitor_ansi
            slot = self.map['ansi']
            data = self.disk[slot['offset']:slot['offset']+slot['size']]
            cursor, desc, rev, init = (a[k]-base.MON_BASE for k in ('H_RC', 'D_DESC', 'D_REV', 'D_ACTIVATE'))
            if (len(data) != 1536 or not 0 < cursor < desc < rev < init < len(data)
                    or data[desc:rev] != b'TC\x02\x08\x18\x50\x0f\x02'):
                raise ValueError('review ANSI/TCAP binding and mutable spans')
            self.switch_links.update(a, LIVECRC=base.crc(data[:cursor]+data[cursor+2:rev]+data[init:]))
        code, _ = self.assemble('monitor-switch', SWITCH_BASE, SWITCHBASE=SWITCH_BASE,
                                HASANSI=int(self.monitor),
                                **self.monitor_bios, **self.switch_links)
        self.place('monitor-switch', 0x2d00, 0x2d00+SWITCH_SIZE, code)
        self.map['monitor-switch']['resident'] = SWITCH_BASE

    def shell(self, name, includes, links):
        if name == 'ccp':
            links.update(VHELPER=VAR_ORIGIN, VPOS=base.position(VAR_RECORD),
                         VSECT=VAR_SECTORS, VCHECK=self.var_crc, VCRC=self.reader_crc)
            includes['entry.inc'] = includes['entry.inc'].replace(
                '        CALL P_COLD', '        CALL P_COLD\n        CALL V_BOOT')
            dispatch = "        CP 'D'\n        JP NZ,VA_INVALID"
            if self.variables.count(dispatch) != 1:
                raise ValueError('VAR option dispatch changed')
            variables = self.variables.replace(dispatch, dispatch.replace('VA_INVALID', 'V_SPECIAL'))
            includes['workspace.inc'] = includes['workspace.inc'].replace(
                '; @var-ccp@', variables + (base.BANK/'var-loader.inc').read_text())
        return super().shell(name, includes, links)

    def variable_helper(self):
        # Keep the helper identical across shell installations. Reuse the CCP's
        # record validator and lookup, with a non-destructive error return.
        self.variables = v = (base.SRC/'ccp/var.inc').read_text()
        validation = base.section(v, '        LD HL,(V_CAP)', 'V_CORRUPT:')
        lookup = base.section(v, 'V_IDENT:', '; Expand selected raw text')
        # The snapshot validator uses the exact same command boundary and
        # alias-name rules as the running shell, including literal REM.
        ccp = (base.SRC/'ccp/ccp.mac').read_text()
        lookup += (base.section(ccp, 'CCP_MATCH:', 'CCP_ECHO:') +
                   base.section(ccp, 'CCP_KREM:', 'CCP_KECHO:') +
                   base.section(ccp, 'CCP_PSKIP:', 'CCP_PFCB:'))
        data, labels = self.assemble('var-file', VAR_ORIGIN, includes={
            'var-check.inc': validation, 'var-lookup.inc': lookup,
        }, VBASE=VAR_ORIGIN, LIVE=self.pd2-256)
        size = VAR_SECTORS * 128
        if VAR_ORIGIN + size > labels['FCB'] or labels['LIMIT'] > base.COMMON:
            raise ValueError('VAR helper exceeds idle application space')
        image = data.ljust(size, b'\0')
        self.store('var-file', VAR_RECORD*128, image, size)
        self.map['var-file']['code_bytes'] = len(data)
        self.var_crc = base.crc(image)

    def catalogue(self, g, abi):
        self.variable_helper()
        super().catalogue(g, abi)
        if any(g['S'+str(i)] != g['S0'] + 7*i for i in range(8)):
            raise ValueError('public slot spacing changed')
        image, labels = self.assemble('rsx-leaf', 0x1000, WINDOW=g['WINDOW'],
                                      INITIAL=base.crc(bytes(1)), PROJ=PROJECTION, GATE0=g['S0'],
                                      NDRABI=abi)
        if (labels['SLOTS'] != 0x1000+len(image) or labels['LIMIT'] > 0x2000 or
                len(image) > 2048 or PROJECTION+152 > base.LOG_BASE):
            raise ValueError('resident leaf layout')
        self.place('leaf-engine', 0x2000, 0x2800, image)
        self.leaf = dict(directory=labels['SLOTS'], resident=len(image),
                         timing=base.select(labels, 'GATE0 VERIFY SUM PAGECRC GRAPH'),
                         limit=labels['LIMIT'], stride=labels['STRIDE'], slots=7,
                         projection=PROJECTION, precommit=labels['PRECOMMIT'], cold_record=COLD_RECORD,
                         kind=g['KIND'], catalogue=['NDR'], exports=['NDR '])

    def data_disk(self, *, stat=None):
        super().data_disk(stat=stat)
        self.assemble('rsx-cli', 0x100)
        self.assemble('monitor-cli', 0x100)
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', 'driveb.dsk',
                        'monitor-cli.bin', '0:MONITOR.COM'], cwd=self.work, check=True)
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', 'driveb.dsk', 'rsx-cli.bin', '0:RSX.COM'],
                       cwd=self.work, check=True)
        return (self.work / 'driveb.dsk').read_bytes()

    def build(self, *args, **kwargs):
        report = super().build(*args, **kwargs)
        report['rsx'] = self.leaf
        report['memory'] = memory_inventory(report)
        return report


def build(args):
    base.build_set(args.profile, args.assembler, args.output, recovery=args.monitor, separate_mapper=True,
                   drive_map=base.LETTERS, saved_media=args.media,
                   builder_type=partial(Builder, demo=args.demo.resolve(), alternate=args.mini))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', type=Path)
    parser.add_argument('--demo', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--monitor', choices=base.RECOVERY_VARIANTS, default='basic')
    parser.add_argument('--mini', action='store_true')
    parser.add_argument('--media', default='2=MMF055,3=MMI008,14=MMF055')
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    build(parser.parse_args())
