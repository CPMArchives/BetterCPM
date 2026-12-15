#!/usr/bin/env python3
"""Exercise numeric PATH and live named searches in the Banked console."""
import json
from pathlib import Path
import tempfile

import check_banked_console_ndr as named
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_files import equates, replace

console = named.console
DATA = ROOT/'docs/engineering/evidence/2.0-console-path'
BRIDGE = 0x1b00
HINT = 'Try NDR LAB B1:, PATH LAB: B0:, WHO, STAT MEM or BIG. EXIT quits.'


def stage(tree):
    # Substitute only the live record transport in the private client build.
    path = tree/'src/utilities/path.mac'
    src = replace(path.read_text(), '; Validate the live layout', 'ENTRY:  PUSH HL',
                  (DATA/'client.inc').read_text())
    check(src.count('LY_PATH') == 4, 'review PATH record references')
    src = src.replace('LY_PATH', 'BP_LIVE')
    for site in ('LD      (BP_LIVE),A', 'LDIR'):
        src = named.change(src, site+'\n        JP      DISPLAY', site+'\n        JP      BP_SAVE')
    path.write_text(src)


class PathProfile(named.Named):
    def __init__(self, work, args, layout, abi):
        super().__init__(work, args, layout, abi)
        ub = console.symbols(work/'unified.lst')
        addr = ub['COM_PATH']
        check(ub['COM_ERR']+1 == addr == ub['COM_END']-13 == 0x6d82, 'numeric path layout')
        params = equates(BRIDGE=BRIDGE, PATHADDR=addr,
                         **{k:layout.sym[k] for k in ('GET', 'PUT', 'WINDOW')})
        code, _ = assemble(work, args.assembler, 'path-bridge', params+(DATA/'bridge.mac').read_text(), BRIDGE)
        self.parts.append((BRIDGE, code, console.commands.COMMAND-512))

    def console(self, src):
        return named.change(super().console(src), named.HINT, HINT)

    def kernel(self, src):
        return named.change(super().kernel(src), '        CP 0F3H',
                            f'        CP 0F4H\n        JP Z,{BRIDGE}\n        CP 0F3H')

    def install(self, disk, sizes):
        check(console.commands.LOADER+sizes['launch'] <= BRIDGE and sizes['provider'] == 512,
              'PATH bridge overlaps loader or provider staging')
        super().install(disk, sizes)
        sizes['path_bridge'] = len(self.parts[-1][1])


def pad(code):
    return code.ljust((len(code)+127)//128*128, b'\0')


class Session(named.Session):
    def __init__(self, work, args, profile, layout, programs, case, split):
        super().__init__(work, args, profile, layout, programs['ndr'], case, split)
        self.extra.append((4, b'PATH    COM', 37, pad(programs['path'])))
        for area in (1, 2):
            code, _ = assemble(work, args.assembler, f'who{area}',
                               equates(AREA=area)+(DATA/'who.mac').read_text(), 256)
            self.extra.append((13+area, b'WHO     COM', 39+2*area, pad(code), area))
        if case == 'protocol':
            code, _ = assemble(work, args.assembler, 'pcheck', (DATA/'probe.mac').read_text(), 256)
            self.extra.append((10, b'PCHECK  COM', 45, pad(code)))
            self.extra.append((12, b'OLDPATH COM', 47, pad(programs['legacy'])))

    def exercise(self, exchange):
        def prompt(label):
            mark = label.encode()+b'> '
            return b'\r\n'+mark+b'\r'+mark+b'_ \r'+mark

        def line(command, reply='', label='B31'):
            exchange(command.encode()+b'\r', b' \r\n'+reply.encode()+prompt(label))

        update = 'Named directories updated (not saved).\r\n'
        passed = '62 KiB COM passed\r\n'
        exchange(b'', (named.TITLE+'\r\n'+HINT+'\r\n').encode()+prompt('B31'))
        line('path', 'PATH: B0:\r\n')
        if self.case == 'lookup':
            line('who', '\n?')
        line('ndr lab b1:', update)
        line('ndr dev b2:', update)
        line('ndr tools b0:', update)
        line('path', 'PATH: B0:[TOOLS]\r\n')
        path = 'PATH: B1:[LAB] | B2:[DEV] | B0:[TOOLS]\r\n'
        line('path lab: dev: tools:', path)
        line('who', 'From B1, user 31\r\n')
        if self.case == 'named':
            line('dev:who', 'From B2, user 31\r\n')
            line('path /del lab:', 'PATH: B2:[DEV] | B0:[TOOLS]\r\n')
            line('who', 'From B2, user 31\r\n')
            line('path /add b01:', 'PATH: B2:[DEV] | B0:[TOOLS] | B1:[LAB]\r\n')
            line('lab:', '', 'B1 [LAB]')
            line('who', 'From B1, user 01\r\n', 'B1 [LAB]')
            line('b31:')
            line('ndr /del dev', update)
            line('ndr dev b3:', update)
            line('path', 'PATH: B2: | B0:[TOOLS] | B1:[LAB]\r\n')
            line('who', 'From B2, user 31\r\n')
            line('big', passed)
            exchange(b'\x0b\x0b\r', b'\rB31> who \r\nFrom B2, user 31\r\n'+prompt('B31'))
        elif self.case == 'lookup':
            line('b3:who', '\n?')
            line('path $2:', 'PATH: $2:\r\n')
            line('who', 'From B2, user 31\r\n')
            line('path', '\n?')
            line('b0:path b1: b0:', 'PATH: B1:[LAB] | B0:[TOOLS]\r\n')
            line('dev:', '', 'B2 [DEV]')
            line('who', 'From B2, user 02\r\n', 'B2 [DEV]')
            line('b31:')
            line('who', 'From B1, user 31\r\n')
            line('path /default', 'PATH: $$: | A0:\r\n')
            line('who', '\r\nDRIVE UNAVAILABLE\r\n')
            line('b0:path tools:', 'PATH: B0:[TOOLS]\r\n')
            line('big', passed)
        elif self.case == 'edits':
            line('path /a b1:', 'Duplicate PATH entry.\r\n')
            line('path /d b3:', 'PATH entry not found.\r\n')
            line('path b0: b32:', 'Invalid PATH user. Use 0 through 31 or a dollar.\r\n')
            line('path', path)
            full = 'PATH: $$: | $0: | B$: | B0:[TOOLS] | B3: | B2:[DEV]\r\n'
            line('path $$: $0: b$: tools: b03: dev:', full)
            line('path /add b1:', 'PATH accepts up to six entries.\r\n')
            line('path', full)
            line('who', 'From B2, user 31\r\n')
            line('path /default', 'PATH: $$: | A0:\r\n')
            line('b0:path b0:', 'PATH: B0:[TOOLS]\r\n')
            line('path /d b0:', 'Cannot delete the last PATH entry.\r\n')
            line('big', passed)
        elif self.case == 'protocol':
            line('oldpath b0:', 'PATH requires a matching BetterCP/M numeric PATH system.\r\n')
            line('pcheck', 'PATH bridge OK\r\n')
            line('path', path)
            line('who', 'From B1, user 31\r\n')
        elif self.case == 'map':
            line('stat mem', named.expected_map(self.split, self.abi))
            line('big', passed)
            line('stat mem', named.expected_map(self.split, self.abi))
            line('path', path)
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


def build_programs(work, args, base):
    original = work/'standard'
    named.clients.distribution.stage_sources(original)
    named.clients.build(original, args.assembler, False)
    tree = work/'clients'
    named.clients.distribution.stage_sources(tree)
    stage(tree)
    named.clients.build(tree, args.assembler, True)
    programs = dict(ndr=(tree/'build/utilities/NDR.COM').read_bytes(),
                    path=(tree/'build/utilities/PATH.COM').read_bytes(),
                    legacy=(original/'build/utilities/PATH.COM').read_bytes())
    clients = json.loads((named.clients.DATA/'results.json').read_text())
    check(digest(programs['legacy']) == clients['reference']['utilities/PATH.COM']['sha256'],
          'Standard PATH drift')
    check(digest(programs['ndr']) == base['ndr_sha256'], 'NDR manager drift')
    return programs


def main():
    args = named.arguments(__doc__)
    proof = named.DATA/'results.json'
    base = json.loads(proof.read_text())
    for name, expected in base['sources'].items():
        check(digest((ROOT/name).read_bytes()) == expected, 'rerun NDR console for '+name)
    pins = json.loads((console.DATA/'results.json').read_text())
    for name in ('assembler', 'simulator'):
        check(digest(getattr(args, name).read_bytes()) == pins[name+'_sha256'], 'wrong '+name)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        observer, provenance = named.stacks.instrument(work, args.source.resolve())
        programs = build_programs(work, args, base)
        cases = ('lookup', 'named', 'edits', 'protocol', 'map')
        profiles = [named.qualify(work/str(abi), args, observer, abi, programs,
                                  profile_type=PathProfile, session_type=Session, cases=cases)
                    for abi in (1, 2)]
    one, two = profiles
    for abi, result in enumerate(profiles, 1):
        for key in ('budget', 'ccp_sha256', 'provider_sha256'):
            check(result[key] == base[f'abi{abi}'][key], 'NDR baseline changed '+key)
    for case in cases:
        if case != 'map':
            check(one['cases'][case]['8000']['transcript_sha256'] ==
                  two['cases'][case]['8000']['transcript_sha256'], 'console mismatch '+case)
    sources = [Path(__file__).resolve(), ROOT/'src/utilities/path.mac', proof, DATA/'bridge.mac',
               DATA/'client.inc', DATA/'probe.mac', DATA/'who.mac']
    print(json.dumps(dict(scope='Live numeric PATH, NDR and polling CCP under cpmsim and SP observer',
                          sources={str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in sources},
                          observer=provenance, programs={k:digest(v) for k, v in programs.items()},
                          abi1=one, abi2=two), indent=2))


if __name__ == '__main__':
    main()
