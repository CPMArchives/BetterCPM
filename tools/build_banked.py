#!/usr/bin/env python3
"""Build the Stage 5B cpmsim reference disks from a checked full-RAM workspace."""
import argparse
from binascii import crc_hqx
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

import fdf_format
import install_banked
import model_banked_rsx as model
import startup_record
from system_layout import expand_layout

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src'
BANK = SRC / 'banked'
PLATFORM = SRC / 'platform/z80pack'
FORMAT = install_banked.FORMAT
COMMON = 0xf900
WARM_KIT = 0x1003  # Immediately after the bank 0 dispatch jump.
LOADER_COPY = 0x1080
NDR_FAIL = 0x5880  # After the cold installation check and before the PDS worker.
RELOAD = 2  # recovery-boot.mac alternate entry, checked against the listing.
SKIP_MON = 0x117e  # ANSI trial only. Independent of CCP startup.
SKIP_CMD = 0x117f  # Recovery trial only, last byte of private boot state.
CORE_END = 0x6e00
NDR_RECORD = (CORE_END - 128) // 128
CCP_RECORD = NDR_RECORD + 8
CCP_COUNT = 68
RECOVERY_STACK = 64
RECOVERY_BASE = CORE_END + 128  # One record for the raw stack and a 64-byte gap.
RECOVERY_RECORD = CCP_RECORD + CCP_COUNT
RECOVERY_VARIANTS = ('basic', 'ansi')
LOG_BASE = 0x7500  # Above the boot stack and disposable recovery dialogue.
LOG_DATA = 0x7f00  # Private history survives a reload of the checked code.
MON_BASE = 0x7800
MON_RECORD = RECOVERY_RECORD + (MON_BASE - RECOVERY_BASE) // 128
STARTUP = (install_banked.SIZE - startup_record.RECORD_SIZE) // 128
LAYOUT = dict(LY_BDOS=0x6000, LY_BIOS=0x600, LY_SYS=0x1800, LY_EXT=0x6d8f)
DRIVERS = ('mapper', 'reader')
DATA_UNITS = install_banked.UNITS
DEFAULT_BINDINGS = (('B', 'mapper', 1),)
NATIVE_PROFILES = ('b-only', 'MMF017', 'MMI008', 'MMF055')
LETTERS = 'ABCDEFGHIJKLMNOP'
SLOTS = 0x4510
CHECKSUMS = SLOTS + 2*80
SELECTORS = CHECKSUMS + 2*32
FULL_SLOTS = 0x5000
FULL_CHECKSUMS = FULL_SLOTS + 16*80


SAVED_RECORD = install_banked.FDF_RECORD + install_banked.FDF_LENGTH // 128
SAVED_BASE = 0x7e00
SAVED_IMAGE = 0x2c00


def media_formats(spec):
    """Provision distinct physical volumes before assigning them to drives."""
    media = dict.fromkeys(LETTERS, 'MMF017')
    if spec == 'ccs':
        return media
    seen = set()
    for item in spec.split(','):
        unit, _, fmt = item.partition('=')
        if unit not in {str(i) for i in range(2, 15)} or unit in seen or fmt not in NATIVE_PROFILES[1:]:
            raise ValueError('expected distinct units 2..14 with MMF017, MMI008 or MMF055')
        seen.add(unit)
        media[LETTERS[int(unit)]] = fmt
    return media


def saved_record(tag, slots):
    """Same encoding as SAVEMAP. Slot 0 names the upper slice, never raw A."""
    if len(tag) != 16 or len(slots) != 16 or slots[1] != 1:
        raise ValueError('invalid saved map or boot drive')
    used = [slot for slot in slots if slot != 255]
    if len(set(used)) != len(used) or any(slot not in range(16) for slot in used):
        raise ValueError('overlapping or invalid volume')
    body = (tag + bytes(slots)).ljust(126, b'\0')
    return body + struct.pack('<H', crc(body))


def ccs_routes(letters):
    """Fixed Stage 5C slices. Unit zero always belongs to the raw reader."""
    if not isinstance(letters, str) or 'B' not in letters or len(set(letters)) != len(letters) or any(
            letter not in LETTERS for letter in letters):
        raise ValueError('drive map needs B and unique letters A through P')
    # Logical A occupies the second CCS slice on unit 15, beyond P.
    return {letter: (index or 15) for index, letter in enumerate(LETTERS) if letter in letters}


def wide_descriptor(source):
    original = "DB 'BDCF',5,4,4,64"
    if source.count(original) != 1:
        raise ValueError('unexpected mapper descriptor')
    return source.replace(original, "DB 'BDCF',5,16,16,64")


def wide_mapper(source):
    """Widen only the slot bounds, leaving the sector-size and command checks alone."""
    for branch in ('JR NC,Z_NODISK', 'JP NC,Z_BADIX', 'JR NC,Z_REQBAD'):
        test = '        CP 4\n        ' + branch
        # The geometry decoder also rejects size codes >= 4.
        if branch == 'JP NC,Z_BADIX':
            test = '        LD A,(BIO_DRIVE)\n' + test
        if source.count(test) != 1:
            raise ValueError('mapper slot check drift')
        source = source.replace(test, test.replace('CP 4', 'CP 16'))
    # A missing slot has a zero binding. Never let it address the raw boot unit.
    unit = '        LD (ZP_DRIVE),A'
    if source.count(unit) != 1:
        raise ValueError('mapper unit assignment drift')
    source = source.replace(unit, '        OR A\n        JP Z,Z_BADIX\n' + unit)
    store = '        LD (ZP_TRACK),A'
    if source.count(store) != 1:
        raise ValueError('mapper track conversion drift')
    return wide_descriptor(source.replace(store, (BANK / 'ccs-slice.inc').read_text().rstrip()))


def resolve_units(drivers, bindings):
    """Resolve logical letters by driver identity, never by link position."""
    if len(set(drivers)) != len(drivers):
        raise ValueError('duplicate storage driver')
    if set(drivers) != set(DRIVERS):
        raise ValueError('reference boot requires the raw reader and native mapper')
    routes = {}
    for letter, driver, unit in bindings:
        if not isinstance(letter, str) or len(letter) != 1 or not 'A' <= letter <= 'P' or letter in routes:
            raise ValueError('invalid or duplicate drive')
        if driver != 'mapper':
            raise ValueError('drive requires native mapper')
        if type(unit) is not int or unit not in DATA_UNITS:
            raise ValueError('unavailable or reserved physical unit')
        if unit in routes.values():
            raise ValueError('duplicate physical unit')
        routes[letter] = unit
    return routes


def resolve_drives(drivers, bindings):
    routes = resolve_units(drivers, bindings)
    # The shared reference BIOS still rejects every SELDSK except B.
    if set(routes) != {'B'}:
        raise ValueError('reference BIOS requires exactly B:')
    return routes


def decode_data_unit(disk, parts, fmt, expected_tables):
    """Follow the emitted z80pack BDCF pointer into the staged common image."""
    mapper, common = parts['mapper'], parts['common']
    start = mapper['offset']
    code = disk[start:start + mapper['size']]
    if code.count(b'BDCF') != 1:
        raise ValueError('missing or ambiguous mapper descriptor')
    info = code.index(b'BDCF')
    if code[info:info+8] != b'BDCF\x05\x04\x04\x40' or info + 16 > len(code):
        raise ValueError('unsupported mapper descriptor')
    physical, tables = struct.unpack_from('<HH', code, info + 8)
    if not (mapper['address'] <= physical <= mapper['address'] + len(code) - 4*6):
        raise ValueError('physical table outside mapper')
    if tables != expected_tables or not (COMMON <= tables <= COMMON + common['size'] - 576):
        raise ValueError('invalid drive table address')
    # The private installer copies this section to COMMON before the first call.
    dph = common['offset'] + tables - COMMON + 80
    if struct.unpack_from('<H', disk, dph + 10)[0] != tables + 80 + 17:
        raise ValueError('invalid B: disk parameter pointer')
    unit = disk[dph + 16]
    if unit not in DATA_UNITS or disk[dph+16:dph+80] != fmt.binding(unit):
        raise ValueError('invalid B: disk binding')
    profile = physical - mapper['address'] + 6*unit
    if code[profile:profile+6] != bytes((5, fmt.cylinders, fmt.sides, 0, 0, 0)):
        raise ValueError('physical geometry mismatch')
    return unit


def crc(data):
    return crc_hqx(data, 0xffff)


def jump(address):
    return struct.pack('<BH', 0xc3, address)


def position(record):
    track, sector = divmod(record, 26)
    return track * 256 + sector + 1


def select(symbols, names):
    return {name: symbols[name] for name in names.split()}


def section(text, start, stop=None):
    """Take complete lines from a shared source. Missing boundaries fail the build."""
    start = text.index('\n' + start) + 1
    end = text.index('\n' + stop, start) + 1 if stop else len(text)
    return text[start:end]


def absolute(source, address):
    return f'        ASEG\n        ORG {address}\n{source}\n        END\n'


def directives(data):
    return '\n'.join('        DB ' + ','.join(map(str, data[i:i+16]))
                     for i in range(0, len(data), 16))


def drive_source(source, native):
    """Select before assembly so the frozen Stage 5B source hashes stay reproducible."""
    pattern = r'^; @native@\n(.*?)^; @reference@\n(.*?)^; @end-drives@\n'
    source = re.sub(pattern, lambda m: m[1 if native else 2], source, flags=re.M | re.S)
    if re.search(r'^; @(native|reference|end-drives)@', source, flags=re.M):
        raise ValueError('incomplete drive source block')
    return source


def recovery_payload(dialogue, log):
    """Pack the disposable dialogue and resident log into one raw read."""
    if RECOVERY_BASE + len(dialogue) > LOG_BASE:
        raise ValueError('dialogue overlaps startup log')
    if LOG_BASE + len(log) > MON_BASE:
        raise ValueError('startup log overlaps monitor')
    payload = dialogue.ljust(LOG_BASE - RECOVERY_BASE, b'\0') + log
    return payload + bytes(-len(payload) % 128)


def memory_text(report):
    """Render the two STAT MEM blocks directly from the Banked link map."""
    parts, gates = report['components'], report['symbols']['gates']
    gate, bound = gates['GATE'], gates['BOUND']
    split, stack = report['split'], report['entry_guard']
    free = 65536 - stack - 32
    if gate != COMMON or stack != bound + (256 if report['abi'] == 1 else 0) or free < 0:
        raise ValueError('invalid STAT memory layout')

    def row(base, length, owner):
        return f'{base:04X}-{base+length-1:04X}  {length:5}  {owner}\r\n'

    header = ('\r\nBetterCP/M Banked 1.0   Memory map (cpmsim trial)\r\n'
              f'MMU split {split:04X}h   TPA {gate-256} bytes ({(gate-256)//1024} KiB)\r\n'
              '\r\nAddress    Bytes  Application view\r\n'
              + row(0, 256, 'Bank 1 page zero')
              + row(256, split-256, 'TPA in bank 1')
              + row(split, gate-split, 'TPA in shared RAM'))
    body = row(gate, bound-gate, 'Common gateway and data')
    if stack > bound:
        body += row(bound, stack-bound, 'Packed NDR names')
    body += (row(stack, 32, 'Application entry stack')
             + row(stack+32, free, 'Unassigned common RAM')
             + f"NDR ABI {report['abi']}, {free} bytes free in common RAM\r\n"
             + '\r\nAddress    Bytes  Selected private allocations\r\n')
    for key, base, title in [('ccp', report['symbols']['ccp']['CCP_ENTRY'], 'Bank 0 CCP'),
                             ('os', gates['OSBASE'], 'Bank 0 gateway continuation'),
                             ('bdos', parts['bdos']['address'], 'Bank 0 BDOS including stack'),
                             ('provider', gates['PROVBASE'], 'Bank 2 gateway continuation')]:
        if base + parts[key]['size'] > split:
            raise ValueError('private allocation exceeds split: ' + key)
        body += row(base, parts[key]['size'], title)
    if 'session' in report:
        for address, size, label in report['session']:
            body += row(address, size, label)
    if 'native' in parts:
        body += row(parts['native']['address'], parts['native']['size'], 'Bank 0 drive tables')
    if 'selectors' in parts:
        body += row(parts['selectors']['address'], parts['selectors']['size'], 'Bank 0 drive selectors')
    if 'saved_map' in report:
        part = parts['saved-map']
        body += row(part['resident'], part['size'], 'Bank 0 drive configuration')
        extra = report['saved_map']['extra_csv_bytes']
        if extra:
            body += row(LOG_DATA + 16, extra, 'Bank 0 extra checksums')
    return header.encode(), body.encode()


class Builder:
    pd2 = 0x17f4

    def __init__(self, workspace, work, assembler, *, recovery=False, monitor=False, separate_mapper=False,
                 data_format=FORMAT, native=None, drive_map=None, saved_media=None):
        self.saved = saved_media is not None
        if self.saved and drive_map != LETTERS:
            raise ValueError('saved maps require a full physical inventory')
        if drive_map is not None:
            if native is not None:
                raise ValueError('cannot combine fixed drive map with native pair')
            ccs_routes(drive_map)
            native = 'b-only'
        self.drive_map = drive_map
        self.tables = FULL_SLOTS if drive_map else SLOTS
        self.primary, self.second, self.pool = ((0x4510, 0x4550, 0x4590) if drive_map else
                                                (0x5000, 0x5280, 0x5500))
        if native is not None and (native not in NATIVE_PROFILES or not separate_mapper or data_format != FORMAT):
            raise ValueError('native trial requires the separate CCS mapper and a supported C: choice')
        if data_format not in install_banked.PROFILES:
            raise ValueError('unsupported data format')
        self.has_fdf = install_banked.FDF_FORMAT in (data_format, native)
        if self.has_fdf and not separate_mapper:
            raise ValueError('MMF055 requires a separate mapper')
        self.mapper_profile = f"        DB 'BCBI',1,{install_banked.PROFILES[data_format]},ABI"
        if separate_mapper and not recovery:
            raise ValueError('separate mapper requires recovery')
        self.separate_mapper = separate_mapper
        if monitor and not recovery:
            raise ValueError('monitor trial requires recovery')
        self.monitor = monitor
        self.recovery = recovery
        self.inputs = workspace / 'build'
        self.work = work
        self.assembler = assembler
        self.runtime = json.loads((self.inputs / 'pds/mcl-runtime.json').read_text())
        self.format = fdf_format.select_fdf(ROOT / 'metadata/DISK.FDF', data_format)
        self.native = native
        self.volumes = {'B': self.format}
        if drive_map:
            if (self.format.raw_tracks, self.format.cks) != (80, 16):
                raise ValueError('fixed CCS slice geometry changed')
            self.volumes = dict.fromkeys(ccs_routes(drive_map), self.format)
        if self.saved:
            self.media = media_formats(saved_media)
            self.volumes = {letter: fdf_format.select_fdf(ROOT / 'metadata/DISK.FDF', fmt)
                            for letter, fmt in self.media.items()}
            self.has_fdf = 'MMF055' in self.media.values()
        if native and native != 'b-only':
            self.volumes['C'] = fdf_format.select_fdf(ROOT / 'metadata/DISK.FDF', native)
        self.module = model.layouts(workspace)[0]['NDR']
        self.disk = bytearray(install_banked.SIZE)
        self.map = {}
        self.sources = {}

    def assemble(self, name, origin, source=None, includes=None, **links):
        if source is None:
            source = (BANK / (name + '.mac')).read_text()

        def include(match):
            filename = match[1]
            if includes and filename in includes:
                return includes[filename]
            path = BANK / filename
            return path.read_text() if path.is_file() else match[0]

        source = ''.join(f'{k} EQU {v}\n' for k, v in links.items()) + source
        for _ in range(2):  # first.mac includes reader.inc which includes crc.inc
            source = re.sub(r'^ +INCLUDE (\S+) *$', include, source, flags=re.M)
        # Keep the pre-map comparison builds byte-for-byte reproducible.
        source = re.sub(r'^; @mapped@\n(.*?)^; @legacy@\n(.*?)^; @end-map@\n',
                        lambda m: m[1 if self.drive_map else 2], source, flags=re.M | re.S)
        if re.search(r'^; @(mapped|legacy|end-map)@', source, re.M):
            raise ValueError('incomplete mapped source block')
        source = re.sub(r'^; @saved@\n(.*?)^; @fixed@\n(.*?)^; @end-saved@\n',
                        lambda m: m[1 if self.saved else 2], source, flags=re.M | re.S)
        if re.search(r'^; @(saved|fixed|end-saved)@', source, re.M):
            raise ValueError('incomplete saved-map source block')
        source = drive_source(source, self.native)
        if '; @mcl-runtime-fixups@' in source:
            source = source.replace('; @mcl-runtime-fixups@',
                                    (self.inputs / 'pds/mcl-fixups.inc').read_text())
        source = source.replace('; @mcl-runtime-workspace@',
                                f"        REPT {self.runtime['size']}\n        DB 0\n        ENDM")
        path = self.work / (name + '.mac')
        path.write_text(expand_layout(source), encoding='ascii')
        self.sources[name] = sha256(path.read_bytes()).hexdigest()
        binary, listing = path.with_suffix('.bin'), path.with_suffix('.lst')
        subprocess.run([self.assembler, '-fb', '-o' + binary.name, '-l' + listing.name, path.name],
                       cwd=self.work, check=True, stdout=subprocess.DEVNULL)
        data = binary.read_bytes()
        if origin and data[:origin] == bytes(origin):
            data = data[origin:]
        symbols = {m[2]: int(m[1], 16) for m in re.finditer(
            r'^([0-9a-fA-F]{4}) .{27}(\w+)(?::|\s+EQU\s)', listing.read_text(), re.M)}
        return data, symbols

    def store(self, name, offset, data, capacity):
        end = offset + len(data)
        if not data or offset < 0 or end > min(len(self.disk), offset + capacity):
            raise ValueError(f'{name} exceeds slot ({len(data)} of {capacity} bytes)')
        for other, part in self.map.items():
            if name == other or offset < part['offset'] + part['size'] and part['offset'] < end:
                raise ValueError(f'{name} overlaps {other}')
        self.disk[offset:end] = data
        self.map[name] = dict(offset=offset, size=len(data), capacity=capacity,
                              sha256=sha256(data).hexdigest())

    def place(self, name, start, limit, data):
        # Record zero is the boot sector. Record one loads at bank 0 address 0100h.
        if not 0x100 <= start < limit <= CORE_END:
            raise ValueError('outside core: ' + name)
        self.store(name, start - 128, data, limit - start)
        self.map[name]['address'] = start

    def component(self, name, start, limit, *args, **kwargs):
        data, symbols = self.assemble(name, start, *args, **kwargs)
        self.place(name, start, limit, data)
        return symbols

    def private_drives(self, g):
        """Bank 0 owns the DPHs, bindings, checksums and logical-to-slot map."""
        if SELECTORS >> 8 != (SELECTORS + 15) >> 8 or (not self.drive_map and len(self.volumes) > 2):
            raise ValueError('invalid private selector layout')
        checksums, stride = (FULL_CHECKSUMS, 16) if self.drive_map else (CHECKSUMS, 32)
        records = bytearray(0x5600-FULL_SLOTS if self.drive_map else SELECTORS-SLOTS)
        index = bytearray([255]*16)
        cursor = checksums
        self.csv_end = 0
        for slot, (letter, fmt) in enumerate(self.volumes.items()):
            if self.drive_map:
                slot = LETTERS.index(letter)
            csv = checksums + slot*stride
            if self.saved:
                expected = {'MMF017': (80, 256), 'MMI008': (160, 512), 'MMF055': (80, 256)}
                if (fmt.raw_tracks, fmt.sector_bytes) != expected[self.media[letter]]:
                    raise ValueError('unsupported slice geometry')
                # Pack variable-length vectors. Extra space follows the private log.
                if cursor <= 0x5600 < cursor + fmt.cks:
                    cursor = LOG_DATA + 16
                csv = cursor
                cursor += fmt.cks
                if cursor > 0x8000:
                    raise ValueError('checksum workspace exceeds private RAM')
                if cursor > LOG_DATA:
                    self.csv_end = cursor
            if fmt.cks > (32 if self.saved else stride) or fmt.dsm >= 1024 or fmt.sector_bytes > 512:
                raise ValueError('unsupported native geometry')
            binding = fmt.binding(self.routes[letter])
            if len(binding) != 64 or bool(binding[19] & 15 or binding[52]) != (fmt.name == 'MMF055'):
                raise ValueError('unexpected native FDF dependency')
            index[LETTERS.index(letter)] = slot
            offset = slot*80
            header = struct.pack('<8H', 0, 0, 0, 0, g['DIRBUF'], self.tables+offset+17,
                                 csv, g['ALVIEW'])
            records[offset:offset+80] = header + binding
        if self.drive_map:
            self.place('selectors', SELECTORS, 0x4600, index)
            self.place('native', FULL_SLOTS, 0x5600, records)
        else:
            self.place('native', SLOTS, 0x4600, records + index)

    def gates(self, data_unit):
        links = {'SLOTS': self.tables} if self.native else {}
        data, g = self.assemble('gates', 0x4000, TIMER=0, NDRSPACE=0, **links)
        self.place('os', 0x4000, 0x4300, data[:g['OSEND']-0x4000])
        self.place('provider', 0x3400, 0x3500, data[g['PROVBASE']-0x4000:g['PROVEND']-0x4000])
        common = bytearray(data[COMMON-0x4000:])
        if self.native:
            self.private_drives(g)
        else:
            self.reference_drives(g, data_unit, common)
        if COMMON + len(common) != g['BOUND']:
            raise ValueError('common boundary')
        self.place('common', 0x2800, 0x3000, common)
        bridge, _ = self.assemble('bridge', 0xc000, COLD=g['COLD'])
        self.place('bridge', 0x3000, 0x3100, bridge)
        return g

    def reference_drives(self, g, data_unit, common):
        tables = g['TABLES']
        # Keep unused DPH slots distinct without making them selectable.
        units = list(range(4))
        units[1], units[data_unit] = units[data_unit], units[1]
        for drive, unit in enumerate(units):
            binding = self.format.binding(unit)
            if len(binding) != 64 or bool(binding[19] & 15 or binding[52]) != self.has_fdf:
                raise ValueError('unsupported disk binding')
            address = tables + 80 * drive
            header = struct.pack('<8H', 0, 0, 0, 0, g['DIRBUF'], address+17,
                                 tables+448+32*drive, tables+320)
            common[address-COMMON:address-COMMON+80] = header + binding

    def catalogue(self, g, abi):
        # This bootstrap catalogue describes one checked NDR carrier. It is
        # independent of any future third-party admission or installation policy.
        m = self.module
        carrier = (self.inputs / 'rsx/NDR.RSX').read_bytes()
        if (m.span != 512 or len(m.payload) != 478 or m.live or m.hooks or m.imports or
                m.exports != ((b'NDR ', 1, 0, 12, 0),) or m.static != (2, 9, 25, 31, 47, 125)):
            raise ValueError('unsupported NDR layout')
        raw = bytearray(carrier[512:512+len(m.payload)].ljust(m.span, b'\0'))
        if any(raw[158:]):
            raise ValueError('NDR table must start empty')
        for off in m.static:
            relative = model.word(raw, off) - model.word(carrier, 10)
            if not 0 <= relative < len(m.payload):
                raise ValueError('unresolved NDR relocation')
            model.put(raw, off, relative)
        packet = (struct.pack('<HHH', 0, m.span, crc(raw[:158])) +
                  struct.pack(f'<{len(m.static)}H', *m.static) +
                  struct.pack('<HHH', 0x8000 | 158, 320, 0xc000 | len(m.payload)) +
                  sha256(raw).digest())
        exports = m.pack()[64+2*len(m.static):m.metadata]
        record = struct.pack('<H8sH', 12+len(packet)+len(exports), b'NDR     ', len(packet))
        record += packet + exports
        pool = struct.pack('<HH', 16, self.pool+4) + record
        self.place('pool', self.pool, SELECTORS if self.drive_map else 0x5600, pool)
        for gen, (base, address) in enumerate(((0x3000, self.primary), (0x6000-m.span, self.second)), 1):
            root = bytearray(model.directory({'NDR': model.stage(m, base)}, gen, ()))
            struct.pack_into('<HHH', root, 16+26, self.pool+4, len(record), crc(record))
            model.put(root, 14, 0)
            model.put(root, 14, crc(root))
            self.place(f'directory{gen}', address, self.second if gen == 1 else self.pool, root)
        self.store('ndr', NDR_RECORD*128, raw, 512)
        # Preserve the negative replacement candidate in the recovery profile.
        raw[158] ^= 1
        self.store('bad-candidate', (NDR_RECORD+4)*128, raw, 512)
        self.component('manager', 0x4300, SLOTS if self.native else 0x4600, PRIMARY=self.primary, SECOND=self.second,
                       DIRLEN=len(root), POOL=self.pool, SLOTS=self.pool, POOLSIZE=len(pool),
                       POOLCRC=crc(pool), NSLOTS=1, PLAN=0x6300, STAGE=0x1c00,
                       **select(g, 'STATE WINDOW TRIAL XTOP MOVEBYTES LEAF'))
        sha, labels = self.assemble('sha256', 0x6500)
        self.place('sha256', 0x3900, 0x3e00, sha)
        for name, origin, dest, limit, links in (
                ('verify', 0x6100, 0x3500, 0x3700, {}),
                ('ndr-leaf', 0x2400, 0x3100, 0x3200,
                 dict(ABI=abi, RECEIVE=0x2500, NR_SERVICE=0x300c, NR_TABLE=0x309e,
                      NDRVIEW=g['BOUND'], STAGE=0x2700, **select(g, 'KIND WINDOW')))):
            data, _ = self.assemble(name, origin, **links)
            self.place(name, dest, limit, data)
        data, _ = self.assemble('receiver', 0x2500, PLAN=0x6300, VERIFY=0x6100,
                                SHA256=0x6500, HASH=labels['HASH'])
        self.place('receiver', 0x3200, 0x3400, data)

    def storage(self, g, drivers):
        bdos = (SRC / 'bdos/unified.mac').read_text()
        if self.drive_map:
            # The unbanked core assumes a four-drive build. Change only its
            # two drive bounds and byte selection for login/protection bits.
            bdos, count = re.subn(r'^        CP +4 +; [^\n]*A-D$', '        CP      16', bdos, flags=re.M)
            if count != 2:
                raise ValueError('BDOS drive check drift')
            mask = section(bdos, 'UA_MASK:', '  ; U04 --')
            bdos = bdos.replace(mask, (BANK / 'drive-mask.inc').read_text() + '\n')
        shared = {'vectors.inc': section(bdos, 'UB_BASE ', '        CSEG'),
                  'core.inc': section(bdos, 'UB_ENTRY:', 'UB_PUBLISH:'),
                  'make.inc': section(bdos, 'UB_MAKE:', 'UB_NEWCLR:'),
                  'newclr.inc': section(bdos, 'UB_NEWCLR:', 'UB_RREAD:'),
                  'write.inc': section(bdos, 'UB_RWRITE:', 'UB_STACK:'),
                  'command.inc': section(bdos, 'UB_STKTOP:', '        .DEPHASE')}
        code, ub = self.assemble('bdos', 0x4600, includes=shared, LY_LERR=0x6d81,
                                 PATHMAX=6, STACKLEN=64, **LAYOUT,
                                 **select(g, 'WINDOW GATE GET PUT'))
        if ub['UB_ENTRY'] != LAYOUT['LY_BDOS'] or ub['COM_ERR'] != 0x6d81:
            raise ValueError('BDOS link addresses changed')
        self.place('files', 0x4600, 0x4900, code[:ub['FILEEND']-0x4600])
        self.place('bdos', 0x6000, LAYOUT['LY_EXT'], code[0x6000-0x4600:])
        bios = (SRC / 'bios/bios.mac').read_text()
        shared = {'setters.inc': section(bios, 'BIOHOME:', '  ; Patch 2026-09-01'),
                  'translate.inc': section(bios, 'BIOSECTR:', 'MC_BASE:'),
                  'monitor.inc': section(bios, 'MH_OUT:', 'BIOCONST:'),
                  'character.inc': section(bios, 'IO_STAT:', 'BIOHOME:'),
                  'list.inc': section(bios, 'BIOLSTST:', 'BIOSECTR:'),
                  'basic.inc': section(bios, 'MC_BASE:', 'BIO_DRIVE:'),
                  'raw.inc': section(bios, 'MC_RAW:', 'MP_MON_END:'),
                  'platform.inc': section((PLATFORM / 'biosplat.inc').read_text(),
                                          'PL_CONST:', '        IF BP_CHECKED EQ 1'),
                  'recordio.inc': (PLATFORM / 'recordio.inc').read_text()}
        links = dict(LY_BIOS=0x600, LY_DISK=0x800, LY_TAB=g['TABLES'], LY_BUF=0xc00,
                     LY_TPA=COMMON, LY_CFG=0xc00, STOPIO=ub['STOPIO'])
        native = dict(SELECTORS=SELECTORS, SLOTCOUNT=len(self.volumes), DIRBANK=ub['DIRBANK']) if self.native else {}
        if self.drive_map:
            native['SLOTCOUNT'] = 16
        bs = self.component('bios', 0x600, 0x800, includes=shared, PL_IMSAI=0,
                            BP_CHECKED=1, CMDFLAGS=0x1895, **links, **native)
        if self.native and bs['ROUTE'] != LAYOUT['LY_BIOS'] + 75:
            raise ValueError('native route entry moved')
        linked = {}
        for driver in drivers:
            if driver == 'reader':
                linked[driver] = self.component('reader', 0x1180, 0x1200,
                                                absolute('        INCLUDE reader.inc', 0x1180))
            else:
                linked[driver] = self.mapper(links, bs)
        return ub, linked, bs

    def fdf_service(self, tables, reader):
        """Load the shared FDF mapping routines in the unused half of the BIOS buffer."""
        base, length = install_banked.FDF_BASE, install_banked.FDF_LENGTH
        if (base, base + length) != (0xc00, 0xe00) or any(f.sector_bytes not in (256, 512) for f in self.volumes.values()):
            raise ValueError('FDF would overlap sector staging')
        src = (SRC / 'rsx/fdf.mac').read_text()
        includes = {'fdf-map.inc': section(src, 'FD_BAD:', 'FD_SUPER:'),
                    'fdf-size.inc': section(src, 'FD_GETSIZE:', '        .DEPHASE')}
        if self.saved:
            old = '        LD B,4\n\nFD_PTR:'
            if includes['fdf-map.inc'].count(old) != 1:
                raise ValueError('FDF slot validation changed')
            includes['fdf-map.inc'] = includes['fdf-map.inc'].replace(old, old.replace('B,4', 'B,16'))
        code, _ = self.assemble('fdf', base, includes=includes, FDFBASE=base, LY_TAB=tables)
        slot = code.ljust(length, b'\0')
        self.place('fdf-space', base, base+length, bytes(length))
        self.store('fdf', install_banked.FDF_RECORD*128, slot, length)
        self.map['fdf'].update(address=base, code_bytes=len(code))
        if self.saved:
            required = next(i for i, fmt in enumerate(self.media.values()) if fmt == 'MMF055')
            binding = tables + 80*required + 16
        elif self.native:
            binding = tables + 96
        else:
            binding = self.map['common']['address'] + tables - COMMON + 96
        self.component('fdf-check', 0x580, 0x600, CHECKBASE=0x580, FDFBASE=base,
                       FDFPOS=position(install_banked.FDF_RECORD), FDFLEN=length, FDFCRC=crc(slot),
                       BINDING=binding,
                       **select(reader, 'READ CRC16'))

    def terminal(self, bios, reader, split):
        """Link the existing host ANSI personality to the private raw BIOS entry."""
        raw_entry = LAYOUT['LY_BIOS'] + 69
        if self.disk[raw_entry-128:raw_entry-125] != jump(bios['MC_RAW']):
            raise ValueError('private BIOS raw entry moved')
        compact = SRC / 'rsx/compact'
        ansi = (compact / 'ansi.mac').read_text()
        raw = section(ansi, 'D_RAW:', 'D_CURSOR:')
        # The private CCP's page zero points at CANCEL, not a BIOS table.
        ansi = ansi.replace(raw, 'D_RAW:  JP MONRAW\n').replace('BASE EQU 08000H', f'BASE EQU {MON_BASE}')
        code, labels = self.assemble('ansi', MON_BASE, ansi,
                                     {'display-renderer.inc': (compact / 'ansi-host.inc').read_text()},
                                     M2BANK=0, HOSTTERM=1, MONRAW=raw_entry)
        if labels['D_NEXT'] != MON_BASE or labels['D_END'] != MON_BASE + len(code):
            raise ValueError('ANSI image boundaries changed')
        padded = code.ljust((len(code)+127)//128*128, b'\0')
        if MON_BASE + len(padded) > min(split, SAVED_BASE if self.saved else LOG_DATA):
            raise ValueError('ANSI exceeds private bank 0')
        self.store('ansi', MON_RECORD*128, padded, len(padded))
        self.map['ansi'].update(address=MON_BASE, code_bytes=len(code))
        return self.component('monitor-init', 0x4200, 0x4300, INITBASE=0x4200, MONIMAGE=MON_BASE,
                              MONDISK=position(MON_RECORD), MONRECS=len(padded)//128, SKIPMON=SKIP_MON,
                              MONCRC=crc(padded), MP_MON=bios['MP_MON'],
                              **select(self.log, 'LGADD LGLINE'), **select(reader, 'READ CRC16'),
                              **select(labels, 'D_ACTIVATE D_ENTRY'))

    def mapper(self, links, bs):
        mapper = (PLATFORM / 'disk.mac').read_text()
        for inc in ('layout.inc', 'profile.inc', 'bioslinks.inc', 'bootfmt.inc'):
            mapper = mapper.replace('        INCLUDE ' + inc, '')
        if mapper.count('        DB ZB_MAP_BYTES') != 1 or mapper.count('        DB 8,80,2,0,0,0') != 1:
            raise ValueError('review raw mapper geometry')
        slots = self.format.raw_record_map()
        if self.has_fdf:
            # Bank 0 CALL 5 enters the CCP's private BDOS. Never re-enter
            # that dispatcher from within a filesystem BIOS transfer.
            if mapper.count('        CALL 5\n') != 1:
                raise ValueError('FDF mapper entry changed')
            mapper = mapper.replace('        CALL 5\n', f'        CALL {install_banked.FDF_BASE}\n')
        mapper = mapper.replace('        DB ZB_MAP_BYTES', directives(slots))
        if self.drive_map:
            mapper = wide_mapper(mapper)
        if self.native:
            physical = bytearray((16 if self.drive_map else 4)*6)
            for letter, fmt in self.volumes.items():
                unit = self.routes[letter]
                physical[6*unit:6*unit+6] = bytes((5, fmt.cylinders, fmt.sides, 0, 0, 0))
            mapper = mapper.replace(section(mapper, '        REPT 4\n        DB 8,80,2,0,0,0', 'ZP_DRIVE:'),
                                    directives(physical)+'\n')
        else:
            mapper = mapper.replace('        DB 8,80,2,0,0,0',
                                    f'        DB 5,{self.format.cylinders},{self.format.sides},0,0,0')
        code, labels = self.assemble('mapper', 0x800, mapper, BP_CHECKED=0, ZB_SLOTS=len(slots),
                                     **links, **select(bs, 'BIO_DRIVE BIO_TRACK BIO_SECTOR BIO_DMA BIO_QUART'))
        if self.separate_mapper:
            base, length = install_banked.MAPPER_BASE, install_banked.MAPPER_LENGTH
            if (base, base + length) != (links['LY_DISK'], links['LY_BUF']):
                raise ValueError('mapper destination drift')
            self.place('mapper-space', base, base + length, bytes(length))
            self.store('mapper', install_banked.MAPPER_RECORD*128, code.ljust(length, b'\0'), length)
            self.map['mapper'].update(address=base, code_bytes=len(code))
        else:
            self.place('mapper', 0x800, 0xc00, code)
        return labels

    def ccp(self):
        source = (SRC / 'ccp/ccp.mac').read_text()
        if self.native:
            # The Banked loader uses the qualified FCB for every extent.
            # Selecting its drive here leaks that drive into the application.
            select_source = section(source, '        LD A,(CCP_QLEN)', 'CL_ENTRYDRIVE:')
            if select_source.count('        LD C,14') != 1:
                raise ValueError('CCP executable drive handoff changed')
            source = source.replace(select_source, '')
        names = (SRC / 'ccp/ndr.inc').read_text()
        layout = (self.inputs / 'profile/layout.inc').read_text()
        for key, value in dict(**LAYOUT, LY_FILE=0x4900, LY_BUF=0x4b00, LY_TPA=COMMON).items():
            layout, count = re.subn(rf'^{key}[ \t]+EQU[ \t]+[^\n]+', f'{key} EQU {value}',
                                    layout, flags=re.M)
            if count != 1:
                raise ValueError('layout symbol ' + key)
        startup_key = '        CALL    CCP_SUPPR'
        if self.recovery:
            startup_key = (BANK / 'recovery-key.inc').read_text() + startup_key
        shared = {'layout.inc': layout,
                  'startup-key.inc': startup_key,
                  'editor-layout.inc': section(source, 'BDOS            EQU', 'STARTBUF        EQU'),
                  'entry.inc': section(source, '        .PHASE  CCPBASE', 'CCP_STARTUP:').split('\n', 1)[1],
                  'cold-dispatch.inc': section(source, 'CCP_STGO:', 'CCP_STLOAD:'),
                  'commands.inc': section(source, 'CCP_SUPPR:', 'CS_DATA:'),
                  'submit.inc': section(source, 'CS_FILE:', 'CS_ZERO:'),
                  'shell.inc': section(source, 'CS_A0CALL:', '; @ndr-ccp@'),
                  'names.inc': section(names, 'CN_NORMAL:', 'CN_PROMPT:'),
                  'prompt-end.inc': section(names, 'CN_PCLOSE:'),
                  'workspace.inc': section(source, '; @ndr-ccp@', '        .DEPHASE').split('\n', 1)[1]}
        return self.link_ccp(shared)

    def link_ccp(self, shared):
        code, labels = self.assemble('ccp', 0x1e00, includes=shared, CCPBASE=0x1e00,
                                     BCSTDISK=position(STARTUP), RAWREAD=0x1180,
                                     **({'SKIPCMD': SKIP_CMD} if self.recovery else {}))
        if labels['CCP_STKTOP'] != 0x1e00 + len(code) or labels['CCP_STKTOP'] > 0x4000:
            raise ValueError('private CCP exceeds gateway boundary')
        self.store('ccp', CCP_RECORD*128, code, CCP_COUNT*128)
        return labels, crc(code.ljust(CCP_COUNT*128, b'\0'))

    def worker(self):
        links = dict(**LAYOUT, LY_PD2=self.pd2, LY_HIST=57604, PW_BASE=0x1700, PL_IMSAI=0,
                     RX_BASE=LAYOUT['LY_EXT']+0xa3, RX_STACK=LAYOUT['LY_EXT']+0x65, BP_CHECKED=1)
        runtime = (SRC / 'system/mcl-worker.inc').read_text()
        raw, symbols = self.assemble('runtime', 0x3000, absolute(runtime, 0x3000), **links)
        if len(raw) != self.runtime['size'] or raw[-19:] != bytes(19):
            raise ValueError('unexpected MCL runtime cache')
        source = (SRC / 'system/pds-worker.mac').read_text().replace('        ORG PW_BASE',
                                                                    '        ORG 05900H')
        includes = {'profile.inc': '', 'layout.inc': ''}
        worker_links = dict(links, MC_SIZE=len(raw)-19, MC_ERROR=symbols['MC_PDSMSG']-0x3000)

        def link(data):
            text = source.replace('; @mcl-runtime@', directives(data[:-19]))
            return self.assemble('worker', 0x5900, text, includes, **worker_links)

        _, labels = link(raw)
        origin = labels['MC_SOURCE']
        relocated, _ = self.assemble('runtime', origin, absolute(runtime, origin), **links)
        expected = bytearray(raw)
        for off in self.runtime['fixups']:
            model.put(expected, off, (model.word(raw, off)+origin-0x3000) & 65535)
        if expected != relocated:
            raise ValueError('MCL fixups')
        data, labels = link(relocated)
        self.place('worker', 0x5900, 0x6000, data)
        self.place('worker-entries', 0x1700, 0x17f4, b''.join(jump(0x5900+i) for i in range(0, 21, 3)))
        return labels

    def services(self, g, ub, abi, batch_limit):
        resolver = (SRC / 'system/rsxresol.mac').read_text().replace('        CSEG', '        ASEG')
        resolver = resolver.replace('        .PHASE  RRBASE', '        ORG RRBASE')
        self.component('resolver', 0x1400, 0x1700, resolver.replace('        .DEPHASE', ''),
                       {'layout.inc': ''}, LY_SYS=0x1800, LY_BDOS=5, LY_RSX=0x1400)
        links = dict(ABI=abi, **select(g, 'GATE LEAF GET PUT KIND SAVEA S0 WINDOW'))
        self.component('ndr-adapter', 0x1203, 0x1300, absolute('        INCLUDE ndr-adapter.inc', 0x1203),
                       **links)
        dispatch = self.component('ndr-dispatch', 0x1303, 0x1400,
                                  absolute('        INCLUDE ndr-dispatch.inc', 0x1303),
                                  NDRCALL=0x1203, **links)
        self.component('path-bridge', 0x1b00, 0x1c00, BRIDGE=0x1b00, PATHADDR=ub['COM_PATH'],
                       **select(g, 'GET PUT WINDOW'))
        batch = self.component('batchinput', 0x5600, batch_limit, BASE=0x5600, **select(ub, 'UB_DMA UB_ENTRY'),
                               **select(g, 'WARM GET WINDOW'))
        return dispatch, batch

    def system(self, g, ub, abi, split, reader, install_id, bios, mapper):
        dispatch, batch = self.services(g, ub, abi, 0x5800 if install_id else 0x5900)
        ccp, checksum = self.ccp()
        worker = self.worker()
        guard = g['BOUND'] + (256 if abi == 1 else 0)
        if guard + 32 > 0x10000:
            raise ValueError('application entry stack exceeds common memory')
        links = dict(STAGE=0x1c00, MANAGE=0x4300, PRIMARY=self.primary, SECOND=self.second,
                     GOODDISK=position(NDR_RECORD), RECORDS=0x1100, COMCRC=0x1102, BADDISK=0x1104,
                     DAMAGE=0x1106, PROFILE=0x1107, PROVCOUNT=4, STAT=0x300c, RR_ENTRY=0x1400,
                     HEAD=0x1884, GATELEN=g['BOUND']-COMMON, DIRLEN=self.map['directory1']['size'],
                     MAXREC=(COMMON-0x100)//128, STACKLEN=64, SPLIT=split, ABI=abi,
                     INSTALLCCP=0x1900, RESUMECCP=0x1903, ENTERCOM=0x1906, CMDERROR=0x190c,
                     SUBACTIVE=0x4a, CMDFLAGS=0x1895, PATHBRIDGE=0x1b00,
                     **select(g, 'GET PUT GATE BOUND KIND LEAF S0 STATE USERSP XTOP XSTACK '
                                 'TOUSER WINDOW VECTOR ABORT BIOS WARM'),
                     **select(ub, 'UB_STACK UB_ENTRY FSBDOS RESETDMA'), **select(reader, 'READ CRC16'),
                     **select(batch, 'XS_ZERO XS_MANAGER'), **select(dispatch, 'TRANSIENT'))
        mmu = (BANK / 'mmu-init.inc').read_text().rstrip()
        reject = '        JP NZ,FAIL'
        validate = '        CALL VALIDATE'
        dispatch_tail = '        JP PUBTAIL' if self.drive_map else '        JP FSBDOS'
        lost = "        LD A,'X'\n        JP FINISH"
        if self.recovery:
            if not install_id:
                raise ValueError('recovery requires the installable profile')
            mmu = (BANK / 'mmu-retry.inc').read_text().rstrip()
            reject = '        JP NZ,NDRFAIL'
            validate = '        CALL WARMKIT+3'
            lost = '        JP NDRFAIL+3'
            self.log_code, self.log = self.assemble('startup-log', LOG_BASE, LOGBASE=LOG_BASE,
                                                   SEPMAP=int(self.separate_mapper), HASFDF=int(self.has_fdf),
                                                   LGDATA=LOG_DATA, **select(links, 'PUT WINDOW'))
            if g['BOOTSP'] > LOG_BASE or LOG_DATA + self.log['LGMAX'] + 4 > split:
                raise ValueError('startup log outside private workspace')
            dispatch_tail = f"        CP 0F6H\n        JP Z,{self.log['LGQUERY']}\n" + dispatch_tail
        if self.native:
            links.update(DPVIEW=g['DPVIEW'], ROUTECHECK=bios['ROUTE'],
                         DRIVEMASK=sum(1 << LETTERS.index(letter) for letter in self.volumes))
        if self.drive_map:
            # No additional common bytes. Keep BIOS state distinct from BDOS.
            raw = self.component('rawio', 0x4130, 0x4200, **select(g, 'WINDOW GET PUT GATE'),
                                 **select(bios, 'BIO_DRIVE BIOREAD BIOWRITE'),
                                 **select(ub, 'DIRBANK UBS_COK'))
            public = self.component('public-bios', 0x4260, 0x4300,
                                    **select(raw, 'RAWDRIVE RAWTRACK RAWSECTOR RAWDMA RAWREAD RAWWRITE BADSEL'),
                                    **select(g, 'BV DIRBUF ALVIEW DPVIEW GET WINDOW'),
                                    LY_TAB=self.tables, **select(bios, 'ROUTE'), LY_BIOS=LAYOUT['LY_BIOS'])
            saved = {}
            if self.saved:
                code, saved = self.assemble(
                    'saved-map', SAVED_BASE, MAPBASE=SAVED_BASE, MAPPOS=position(SAVED_RECORD),
                    BOOTIO=mapper['Z_BOOTIO'], MAPID=install_id, SELECTORS=SELECTORS,
                    **select(links, 'STAGE READ CRC16 GET WINDOW'))
                if saved['LOADMAP'] != SAVED_BASE or SAVED_IMAGE < 0x2800 + self.map['common']['size']:
                    raise ValueError('invalid saved map staging')
                self.place('saved-map', SAVED_IMAGE, SAVED_IMAGE + LOG_DATA - SAVED_BASE, code)
                self.map['saved-map']['resident'] = SAVED_BASE
                self.degraded = saved['DEGRADED']
            query = self.component('drive-query', 0x5f40, 0x6000, SLICE_TRACKS=self.format.raw_tracks,
                                   **select(mapper, 'Z_PHYSICAL Z_DPH'), **select(bios, 'ROUTE'),
                                   **select(g, 'WINDOW GET PUT BDCF'),
                                   **(select(saved, 'SAVEMAP') if self.saved else {}))
            adapter = self.component('public-bdos', 0x1350, 0x1400,
                                     **select(ub, 'UB_ENTRY RESETDMA USERDMA UB_DRIVE FSBDOS'),
                                     **select(raw, 'RAWDMA DISKCALL INVALIDATE'), **select(query, 'DRIVEQUERY'),
                                     INSTALL=0x5800, WARMKIT=WARM_KIT, **select(g, 'GET PUT WINDOW VECTOR'),
                                     DEFAULT=0 if 'A' in self.volumes else 1,
                                     **(dict(ROUTE=bios['ROUTE']) if self.saved else {}))
            links.update(select(public, 'PUBLICBIOS'))
            links.update(select(adapter, 'PUBRESET PUBIO PUBINIT PUBDMA PUBTAIL SYNCIO'))
        k = self.component('system', 0x100, 0x540,
                           includes={'mmu-setup.inc': mmu, 'reject-ndr.inc': reject,
                                     'warm-validate.inc': validate, 'invalid-live.inc': lost,
                                     'final-dispatch.inc': dispatch_tail},
                           **({'NDRFAIL': NDR_FAIL, 'WARMKIT': WARM_KIT} if self.recovery else {}), **links)
        ccp_checks = {'ccp-check.inc': '        JP NZ,FAIL',
                      'ccp-crc.inc': "        LD A,'Q'\n        JP FINISH"}
        cold = k['START']
        if install_id:
            cold = 0x5800
            if self.recovery:
                retry = self.component('recovery-return', NDR_FAIL, 0x5900, RELOAD=RELOAD,
                                       NDRFAIL=NDR_FAIL, WARMKIT=WARM_KIT,
                                       **select(k, 'OPENED GRANT ACTIVE FAIL'),
                                       **select(links, 'STATE HEAD'), **select(self.log, 'LGADD LGLINE'))
                if retry['WARMFAIL'] != NDR_FAIL + 3:
                    raise ValueError('warm recovery entry moved')
                warm = self.component('recovery-warm', WARM_KIT, LOADER_COPY,
                                      WARMKIT=WARM_KIT, SHADOW=LOADER_COPY, REPORT=retry['REPORT'],
                                      **select(k, 'ACTIVE VALIDATE FAIL'),
                                      **select(links, 'CRC16 PRIMARY SECOND KIND MANAGE'))
                expected = b''.join(jump(warm[name]) for name in ('KEEP', 'CHECK', 'RESTORE'))
                if self.disk[WARM_KIT-128:WARM_KIT-128+len(expected)] != expected:
                    raise ValueError('warm recovery jump table drift')
                self.place('loader-shadow', LOADER_COPY, 0x1100, bytes(128))
                ccp_checks = {'ccp-check.inc': '        JP NZ,CCPFAIL',
                              'ccp-crc.inc': '        JP CCPFAIL'}
                links['CCPFAIL'] = retry['CCPFAIL']
            self.component('install', cold, NDR_FAIL if self.recovery else 0x5900,
                           includes={'mapper-profile.inc': self.mapper_profile},
                           INSTALLBASE=cold, ABI=abi, MAPID=install_id,
                           RECORDPOS=position(install_banked.OFFSET // 128), TABLES=g['TABLES'],
                           **select(links, 'STAGE READ CRC16'), **select(k, 'START FINISH'))
        if self.drive_map:
            cold = adapter['PUBCOLD']
        for dest, target in [('DOCOLD', cold), ('DOWARM', k['RESTART']), ('OSDISP', k['DISPATCH'])]:
            self.place(dest, g[dest], g[dest]+3, jump(target))
        state_end = SKIP_CMD if self.recovery else 0x1180
        self.place('boot-state', 0x1100, SKIP_MON if self.monitor else state_end,
                   struct.pack('<HHHBBH', 0, 0, position(NDR_RECORD+4), 0, 1, 0))
        if self.monitor:
            self.place('skip-monitor', SKIP_MON, SKIP_CMD, bytes(1))
        if self.recovery:
            self.place('skip-command', SKIP_CMD, 0x1180, bytes(1))
        links.update(SYS=0x1800, LY_SYS=0x1800, LY_LERR=ub['COM_ERR'], LY_FCB=0x4900+109,
                     LY_BUF=0x4b00, COREBDOS=0x6000, CCPDISK=position(CCP_RECORD), CCPRECS=CCP_COUNT,
                     CCPCRC=checksum, ENTRYGUARD=guard, INITSP=guard+32, CHECKVIEW=dispatch['CHECKVIEW'],
                     CCP_ENTRY=ccp['CCP_ENTRY'], **select(k, 'FAIL FINISH OVERSIZE SWEEPCOM RUNCRC OPENED RESTART'))
        launch = self.component('launch', 0x1900, 0x1b00, includes=ccp_checks, **links)
        banner = '        LD DE,BANNER'
        if self.recovery:
            links.update(select(self.log, 'LGADD EVSHELL'))
            banner = '        LD A,EVSHELL\n        CALL LGADD\n' + banner
        if self.monitor:
            init = self.terminal(bios, reader, split)
            links['STARTMON'] = init['START']
            banner = '        CALL STARTMON\n' + banner
        ccp_checks['console-banner.inc'] = banner
        console = self.component('console', 0x4c00, 0x4eff, includes=ccp_checks,
                       MONBASE=0x648, MONCALL=0x642, PD2=self.pd2,
                       COMPOSE=worker['PW_COMPOSE'], PDSWARM=worker['PW_WARM'], UB_LISTE=ub['UB_LISTE'],
                       XS_LINE=batch['XS_LINE'], LOCALCALL=dispatch['LOCALCALL'],
                       **select(ccp, 'CCP_STKTOP CCP_BOOTCMD CCP_MTOOBIG CCP_MREAD CS_CANCEL'), **links)
        for address, table, names in (
                (0x1900, launch, 'INSTALL RESUME COMTRANSFER LOAD REJECTEDCOM'),
                (0x4c00, console, 'STARTCCP AGAIN PRIVATE LOGIN USERPRINT CANCEL CHECKSUM REFUSED USERLINE')):
            expected = b''.join(jump(table[name]) for name in names.split())
            if self.disk[address-128:address-128+len(expected)] != expected:
                raise ValueError('entry table drift')
        self.place('extension', LAYOUT['LY_EXT'], 0x6df4, jump(0x4c06)+jump(0x4c09))
        self.place('command', 0x1874, 0x1877, jump(0x1909))
        return guard, select(ccp, 'CCP_ENTRY CCP_STACK CCP_STKTOP')

    def recovery_loader(self, abi, tag, mapper, tables):
        """Seal the dialogue after the core, providers and installation ID are final."""
        base = RECOVERY_BASE
        first = dict(RECBASE=base, RECSTACK=RECOVERY_STACK, RECPOS=position(RECOVERY_RECORD))
        _, symbols = self.assemble('recovery-boot', 0, RECLEN=128, RECCRC=0, **first)
        cold = (BANK / 'install.mac').read_text()
        platform = (PLATFORM / 'biosplat.inc').read_text()
        system = SRC / 'system'
        shared = {
            'input.inc': section(platform, 'PL_CONST:', 'PL_CONOT:'),
            'check-install.inc': section(cold, '        XOR A', '        ; All four slots'),
            'match.inc': section(cold, 'MATCH:', '        END'),
            'mapper-profile.inc': self.mapper_profile,
            'map.inc': directives(tag),
            'command-record.inc': (system / 'command-record.inc').read_text(),
            'sum.inc': section((system / 'pds-directory.inc').read_text(), 'PW_SUM256:'),
        }
        spans = {}
        for name, record, count in [('ndr', NDR_RECORD, 4), ('ccp', CCP_RECORD, CCP_COUNT),
                                    ('core', 1, (CORE_END - 256) // 128)]:
            if name != 'core':
                part = self.map[name]
                if (part['offset'], part['capacity']) != (record*128, count*128):
                    raise ValueError('unexpected recovery span: ' + name)
                spans[name.upper() + 'POS'] = position(record)
            if not 0 < count < 256 or 0x100 + count*128 > base-RECOVERY_STACK:
                raise ValueError('recovery staging overflow: ' + name)
            spans[name.upper() + 'COUNT'] = count
            spans[name.upper() + 'CRC'] = crc(self.disk[record*128:(record+count)*128])
        if self.separate_mapper:
            part = self.map['mapper']
            start, size = part['offset'], part['size']
            spans.update(MAPPOS=position(start//128), MAPBASE=part['address'], MAPLEN=size,
                         MAPCRC=crc(self.disk[start:start+size]), MAPINFO=mapper['Z_INFO'],
                         MAPPHYS=mapper['Z_PHYSICAL'], MAPTABLE=tables)
        if self.has_fdf:
            spans['FDFCHECK'] = self.map['fdf-check']['address']
        if self.saved:
            spans.update(LOADMAP=SAVED_BASE, MAPIMAGE=SAVED_IMAGE, DEGRADED=self.degraded,
                         LGLINE=self.log['LGLINE'], ROUTES=SELECTORS, FINDDPH=mapper['Z_DPH'],
                         MAPSIZE=self.map['saved-map']['size'])
        source = wide_descriptor((BANK / 'recovery.mac').read_text()) if self.drive_map else None
        if self.saved:
            # Additional cold checks put the failure target beyond JR range.
            if source.count('JR NZ,FAILED') != 2:
                raise ValueError('recovery failure branches changed')
            source = source.replace('JR NZ,FAILED', 'JP NZ,FAILED')
        code, _ = self.assemble('recovery', base, source=source, includes=shared, RECBASE=base, STAGE=0x100,
                                RECSTACK=RECOVERY_STACK,
                                SEPMAP=int(self.separate_mapper), HASFDF=int(self.has_fdf),
                                RECORDPOS=position(install_banked.OFFSET // 128),
                                BCSTPOS=position(STARTUP), LY_SYS=install_banked.BASE,
                                ABI=abi, SKIPCMD=SKIP_CMD, PAUSE=0, HASANSI=int(self.monitor),
                                SKIPMON=SKIP_MON, **select(symbols, 'READ CRC16 FAIL RELOAD'),
                                **select(self.log, 'LGINIT LGSHOW LGADD'), **spans)
        padded = recovery_payload(code, self.log_code)
        start = RECOVERY_RECORD * 128
        end = start + len(padded)
        if base + len(padded) > MON_BASE or end > min(MON_RECORD * 128, install_banked.OFFSET):
            raise ValueError('recovery exceeds reserved records')
        if any(self.disk[start:end]) or any(
                part['offset'] < end and part['offset'] + part['capacity'] > start
                for part in self.map.values()):
            raise ValueError('occupied recovery records')
        self.store('recovery', start, padded, (MON_RECORD-RECOVERY_RECORD)*128)
        self.map['recovery'].update(address=base, dialogue_bytes=len(code), log_address=LOG_BASE,
                                    dialogue_free=LOG_BASE-base-len(code), stack_base=base-RECOVERY_STACK,
                                    log_bytes=len(self.log_code), log_data_address=LOG_DATA)
        loader, final = self.assemble('recovery-boot', 0, RECLEN=len(padded), RECCRC=crc(padded), **first)
        if final['RELOAD'] != RELOAD or any(symbols[k] != final[k] for k in ('READ', 'CRC16', 'FAIL')):
            raise ValueError('recovery loader entry moved')
        return loader

    def recovery_stat(self, report):
        """Link STAT against the actual gateway, private allocations and map identifier."""
        gates = report['symbols']['gates']
        start = self.map['common']['offset']
        header, body = memory_text(report)
        tag = bytes.fromhex(report['map_id'])
        tables = ''
        for name, block in [('BMJUMPS', self.disk[start:start+78]), ('BMIDS', tag*2),
                            ('BMLOW', header+b'$'), ('BMBODY', body+b'$')]:
            tables += name + ':\n' + directives(block) + '\n'
        source = (SRC / 'utilities/stat.mac').read_text()
        source = source.replace(section(source, 'MEMREPORT:', 'MEMBAD:'),
                                '        INCLUDE stat-log.inc\n' + tables)
        source = source.replace('        CALL    ISMEM\n', """        LD DE,LGKEY
        LD C,3
        CALL ISEXACT
        JR NZ,LGOTHER
        LD A,1
        LD (LGMODE),A
        JP MEMREPORT
LGOTHER: CALL    ISMEM
""")
        source = source.replace('        CSEG\n', '        ASEG\n').replace(
            '        .PHASE  0103H', '        ORG 0103H').replace('        .DEPHASE', '')
        code, labels = self.assemble('stat', 0x103, source,
            SEPMAP=int(self.separate_mapper), HASFDF=int(self.has_fdf),
            includes={'common/duselect.inc': (SRC / 'utilities/common/duselect.inc').read_text()},
            BMGATE=gates['GATE'], BMWARM=gates['BIOS']+3, SPLIT=report['split'])
        if labels['START'] != 0x103 or 'LGOTHER' not in labels or 'LGREAD' not in labels:
            raise ValueError('STAT link drift')
        return jump(0x103) + code

    def write_diskdefs(self, fmt=None):
        fmt = fmt or self.format
        skew = ','.join(str(i-1) for i in fmt.sector_ids)
        (self.work / 'diskdefs').write_text(
            f'diskdef banked\n seclen {fmt.sector_bytes}\n tracks {fmt.raw_tracks}\n'
            f' sectrk {len(fmt.sector_ids)}\n blocksize {fmt.block_bytes}\n maxdir {fmt.drm+1}\n'
            f' skewtab {skew}\n boottrk {fmt.off}\n os p2dos\nend\n')

    def data_disk(self, *, stat=None):
        """Make a minimal B disk. The larger interactive demo belongs to qualification."""
        from build_batch import normalized
        src = normalized((SRC / 'utilities/submit.mac').read_text())
        old = "SU_OUTFCB:      DB      1,'$$$     '"
        if src.count(old) != 1:
            raise ValueError('SUBMIT queue drive selection')
        submit, _ = self.assemble('submit', 0x100, src.replace(old, old.replace('1,', '2,')))
        stock = (self.inputs / 'utilities/SUBMIT.COM').read_bytes()
        fcb = b'\x01$$$     SUB'
        if stock.count(fcb) != 1 or submit != stock.replace(fcb, b'\x02'+fcb[1:]):
            raise ValueError('SUBMIT changed beyond queue drive')
        commands = ('RANDOM, BIG and STAT MEM require the demo B disk.' if stat is None else
                    'Try STAT LOG or STAT MEM. BIG and RANDOM need the demo disk.')
        info = self.assemble('info', 0x100, includes={
            'info-commands.inc': f"        DB '{commands}',13,10,'$'"})[0]
        files = {'0:SUBMIT.COM': submit, '0:EXIT.COM': self.assemble('exit', 0x100)[0],
                 '0:INFO.COM': info,
                 '31:STARTUP.SUB': b'B0:INFO\r\n'.ljust(128, b'\x1a')}
        if self.drive_map:
            import build_rcp_transients as rcp
            base, symbols = self.assemble('dir', rcp.ORIGIN, rcp.dir_source(banked=True))
            files['0:DIR.COM'] = rcp.transient(base, symbols['BC_DIR'], symbols['UV_CHECK'], symbols['UV_TDIR'])
            extra = {}
            if self.saved:
                for key, fmt in [('mmi', 'MMI008'), ('mmf', 'MMF055')]:
                    entry = fdf_format.select_fdf(ROOT / 'metadata/DISK.FDF', fmt)
                    extra[key+'-binding.inc'] = directives(entry.binding(1)[1:])
                files['0:COLD.COM'] = jump(COMMON + 3)
            files['0:CONFIG.COM'] = self.assemble('config-show', 0x100, includes={**extra,
                'profile-name.inc': directives(self.format.name.encode('ascii') + b'\r\n\r\n$'),
                'profile-binding.inc': directives(self.format.binding(1)[1:])})[0]
        if stat is not None:
            files['31:STAT.COM'] = stat
        self.write_diskdefs()
        disk = self.work / 'driveb.dsk'
        disk.write_bytes(b'\xe5' * self.format.image_bytes)
        for name, content in files.items():
            (self.work / 'seed').write_bytes(content)
            subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', disk.name, 'seed', name],
                           cwd=self.work, check=True)
        return disk.read_bytes()

    def map_tag(self, end):
        return sha256(b'BCPM console map v1\0' + self.disk[128:end]).digest()[:16]

    def build(self, abi, split, startup, *, bindings=DEFAULT_BINDINGS, drivers=DRIVERS, installable=False):
        if abi not in (1, 2) or split not in (0x8000, 0xc000):
            raise ValueError('unsupported cpmsim profile')
        if self.drive_map:
            if not installable or bindings != DEFAULT_BINDINGS or drivers != DRIVERS:
                raise ValueError('fixed CCS map requires its own installed routes')
            routes = ccs_routes(self.drive_map)
        elif self.native:
            routes = resolve_units(drivers, bindings)
            if routes != {letter: LETTERS.index(letter) for letter in self.volumes} or not installable:
                raise ValueError('native trial requires fixed B: and optional C: on matching units')
        else:
            routes = resolve_drives(drivers, bindings)
        # Writable selections live outside the fixed core. Start its four slots in identity order.
        template_unit = 1 if installable else routes['B']
        self.routes = routes
        g = self.gates(template_unit)
        self.catalogue(g, abi)
        ub, linked, bios = self.storage(g, drivers)
        if self.has_fdf:
            self.fdf_service(g['TABLES'], linked['reader'])
        query, symbols = self.assemble('memquery', 0x540, SPLIT=split, **select(g, 'GET WINDOW'))
        if symbols['MAPID'] != 0x540 + len(query) - 16 or query[-16:] != bytes(16):
            raise ValueError('map ID placeholder')
        self.place('memquery', 0x540, symbols['MAPID'], query[:-16])
        guard, ccp = self.system(g, ub, abi, split, linked['reader'],
                                 symbols['MAPID'] if installable else None, bios, linked['mapper'])
        self.store('startup', STARTUP*128, startup_record.build(startup, system_base=LAYOUT['LY_SYS']), 256)
        end = install_banked.OFFSET if installable else len(self.disk)
        tag = self.map_tag(end)
        if installable:
            self.store('installation', end, install_banked.record(tag, abi, routes['B'], self.format.name), 128)
        self.place('map-id', symbols['MAPID'], 0x600, tag)
        if self.saved:
            self.store('saved-map-record', SAVED_RECORD*128, saved_record(tag, range(16)), 128)
        if self.recovery:
            first = self.recovery_loader(abi, tag, linked['mapper'], g['TABLES'])
        else:
            core = self.disk[128:CORE_END-128]
            first, _ = self.assemble('first', 0, CORELEN=len(core), CORECRC=crc(core))
        self.store('boot', 0, first, 128)
        # The published table must be the one used by the live DPH lookup.
        part = self.map['mapper']
        dph = part['offset'] + linked['mapper']['Z_DPH'] - part['address']
        if self.disk[dph:dph+3] != struct.pack('<BH', 0x21, g['TABLES']):
            raise ValueError('mapper drive table reference changed')
        if self.native:
            raw = self.map['native']['offset']
            selectors = self.map['selectors']['offset'] if self.drive_map else raw+SELECTORS-SLOTS
            for letter, unit in routes.items():
                slot = self.disk[selectors+LETTERS.index(letter)]
                start = raw+80*slot+16
                if slot >= (16 if self.drive_map else len(routes)) or (
                        self.disk[start:start+64] != self.volumes[letter].binding(unit)):
                    raise ValueError('private route mismatch: ' + letter)
            actual = routes['B']
        else:
            actual = decode_data_unit(self.disk, self.map, self.format, g['TABLES'])
        if actual != template_unit:
            raise ValueError('linked B: unit differs from installation request')
        if installable:
            actual = self.disk[install_banked.OFFSET+7]
            if actual != routes['B']:
                raise ValueError('installed B: unit differs from installation request')
        symbols = dict(gates=select(g, 'GATE BOUND XTOP WINDOW OSSP BOOTSP LEAFSP XSTACK '
                                        'OSBASE OSEND PROVBASE PROVEND CBSP SVSP BIOS S0'),
                       ccp=ccp, bdos=select(ub, 'UB_STACK UB_STKTOP UB_TABLE UB_USERNO '
                                                            'UB_BAD UB_CLOSE UB_RENAME FCB'))
        profile = {'recovery': dict(variant='ansi' if self.monitor else 'basic')} if self.recovery else {}
        if self.separate_mapper:
            profile['recovery']['separate_mapper'] = True
        if self.saved:
            if self.csv_end and self.log['LGMAX'] + 4 > 16:
                raise ValueError('log overlaps checksum vectors')
            extra = self.csv_end - LOG_DATA - 16 if self.csv_end else 0
            profile['saved_map'] = dict(record=SAVED_RECORD, formats=self.media, extra_csv_bytes=extra)
        return dict(**profile, storage=dict(raw_boot=dict(driver='reader', unit=0),
                                 drives={letter: dict(driver='mapper', unit=routes[letter], format=fmt.name)
                                         for letter, fmt in self.volumes.items()}),
                    symbols=symbols, split=split, abi=abi, common=COMMON, bound=g['BOUND'], entry_guard=guard,
                    map_id=tag.hex(), components=self.map, sources=self.sources,
                    assembler_sha256=sha256(self.assembler.read_bytes()).hexdigest(),
                    boot_sha256=sha256(self.disk).hexdigest())


def build_set(workspace, assembler, output, *, bindings=DEFAULT_BINDINGS, drivers=DRIVERS,
              installable=False, recovery=None, separate_mapper=False, data_format=FORMAT, native=None,
              drive_map=None, saved_media=None, builder_type=Builder):
    """Publish complete sets only. Leave existing disks and users' work alone."""
    if recovery is not None and recovery not in RECOVERY_VARIANTS:
        raise ValueError('unknown recovery profile')
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        stage = Path(folder) / 'images'
        for abi in (1, 2):
            for split in (0x8000, 0xc000):
                dest = stage / f'abi{abi}' / f'{split:04X}'
                dest.mkdir(parents=True)
                with tempfile.TemporaryDirectory() as tmp:
                    builder = builder_type(workspace, Path(tmp), assembler, recovery=recovery is not None,
                                      monitor=recovery == 'ansi', separate_mapper=separate_mapper,
                                      data_format=data_format, native=native, drive_map=drive_map,
                                      saved_media=saved_media)
                    report = builder.build(abi, split, 'B0:SUBMIT STARTUP',
                                           bindings=bindings, drivers=drivers,
                                           installable=installable or recovery is not None)
                    stat = builder.recovery_stat(report) if recovery else None
                    if recovery:
                        report['recovery'].update(stat_sha256=sha256(stat).hexdigest(), stat_bytes=len(stat))
                    data = builder.data_disk(stat=stat)
                    report['data_sha256'] = sha256(data).hexdigest()
                    unit = report['storage']['drives']['B']['unit']
                    (dest / f'drive{"abcd"[unit]}.dsk').write_bytes(data)
                    if drive_map:
                        sizes = {}
                        for letter, drive in report['storage']['drives'].items():
                            fmt = builder.volumes[letter]
                            drive['first_track'] = fmt.raw_tracks if letter == 'A' else 0
                            contents = data if letter == 'B' else b'\xe5' * fmt.image_bytes
                            drive['sha256'] = sha256(contents).hexdigest()
                            if letter != 'B':
                                end = (drive['first_track'] + fmt.raw_tracks) * fmt.raw_track_bytes
                                unit = drive['unit']
                                sizes[unit] = max(sizes.get(unit, 0), end)
                        for unit, size in sizes.items():
                            (dest / f'drive{LETTERS[unit].lower()}.dsk').write_bytes(b'\xe5' * size)
                    elif 'C' in builder.volumes:
                        blank = b'\xe5' * builder.volumes['C'].image_bytes
                        (dest / 'drivec.dsk').write_bytes(blank)
                        report['storage']['drives']['C']['sha256'] = sha256(blank).hexdigest()
                    (dest / 'drivea.dsk').write_bytes(builder.disk)
                    (dest / 'map.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')
        stage.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--output', type=Path, required=True, help='new directory for the four builds')
    parser.add_argument('--data-unit', type=int, choices=DATA_UNITS, default=1,
                        help='cpmsim physical unit for logical B: (default 1, raw boot stays on 0)')
    parser.add_argument('--installable', action='store_true',
                        help='read a separate drive selection record on cold boot')
    parser.add_argument('--recovery', choices=RECOVERY_VARIANTS,
                        help='include the raw recovery console and matching STAT (implies --installable)')
    parser.add_argument('--separate-mapper', action='store_true',
                        help='load the mapper from its own raw records (requires --recovery)')
    parser.add_argument('--data-format', choices=('MMF017', install_banked.FDF_FORMAT), default='MMF017',
                        help='B: format, CCS by default. MMF055 requires --separate-mapper')
    parser.add_argument('--native', choices=NATIVE_PROFILES,
                        help='private drive tables with CCS on B: and optional C: format')
    parser.add_argument('--drive-map', help='fixed CCS trial, e.g. B, BDFP or ABCDEFGHIJKLMNOP')
    parser.add_argument('--saved-media', help='enable CONFIG /SAVE on 16 slots, e.g. ccs or 2=MMF055,3=MMI008')
    args = parser.parse_args()
    if args.saved_media is not None:
        if args.drive_map is not None:
            parser.error('--saved-media supplies its own full inventory')
        args.drive_map = LETTERS
        try:
            media_formats(args.saved_media)
        except ValueError as exc:
            parser.error(str(exc))
    if args.drive_map is not None:
        if args.native or not args.separate_mapper or args.data_unit != 1 or args.data_format != 'MMF017':
            parser.error('--drive-map requires --separate-mapper and default B: without --native')
        try:
            ccs_routes(args.drive_map)
        except ValueError as exc:
            parser.error(str(exc))
    if args.native and (not args.separate_mapper or args.data_unit != 1 or args.data_format != 'MMF017'):
        parser.error('--native requires --separate-mapper and the default B: format and unit')
    if args.separate_mapper and not args.recovery:
        parser.error('--separate-mapper requires --recovery')
    if args.data_format == install_banked.FDF_FORMAT and not args.separate_mapper:
        parser.error('MMF055 requires --separate-mapper')
    if not args.assembler:
        parser.error('z80asm required')
    fmt = FORMAT if args.data_format == 'MMF017' else args.data_format
    bindings = [('B', 'mapper', args.data_unit)]
    if args.native and args.native != 'b-only':
        bindings.append(('C', 'mapper', 2))
    build_set(args.workspace.resolve(), args.assembler.resolve(), args.output, native=args.native,
              bindings=DEFAULT_BINDINGS if args.drive_map else bindings, drive_map=args.drive_map,
              installable=args.installable, recovery=args.recovery,
              separate_mapper=args.separate_mapper, data_format=fmt, saved_media=args.saved_media)


if __name__ == '__main__':
    main()
