#!/usr/bin/env python3
"""Map a checked cpmsim-fullram build for the BetterCP/M Banked 1.0 placement audit."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

# Each resident binary is split at listing symbols. A leading "-" starts at
# the binary origin (two jump tables have no label). Aliases cost zero extra.
PARTS = [
    ("z80pack/gateway", "LY_SYS", """
SYS_INIT Private System entry, COM handoff and reconstruction
SYS_STACK Private Reconstruction stack
SYS_COMSTART Private Transient launch and reserved bytes
ECB_MAGIC Private Environment descriptor
CPTCOUNT Private CPX control and persistent profile
SINIBODY Private Gateway setup"""),
    ("bdos/bdos", "LY_BDOS", """
UB_ENTRY Private Dispatch and return
UB_VERSION Private Character services and version
UB_RESET Private Disk selectors and context
UB_SFIRST Private Directory search and file operations
UB_READ Private Record I/O and allocation helpers
UB_ALLOGIN Private Allocation vector maintenance
UB_DIRLOAD Private Directory I/O, checksums and error paths
UB_OLDSP Private BDOS state and saved pointers
UB_STACK Private BDOS stack
UB_STKTOP Padding Fill before command state
COM_ERR Private Command error and PATH"""),
    ("z80pack/extensions", "LY_EXT", """
- Private Internal jump table and extension calls
AD_LOGIN Private File adapters
CL_NEXT Private COM load and recovery
EX_OLDSP Private Saved context
BCV_DESC Visible Function 180 descriptor and strings"""),
    ("z80pack/disk", "LY_DISK", """
- Private Controller jumps, select, mapping and transfers
Z_API Private Function 181 dispatch and copy
Z_INFO Visible BDCF descriptor and physical profiles
ZP_DRIVE Private Raw transfer state
Z_CMP Private Identity comparison and build ID"""),
    ("z80pack/bios", "LY_BIOS", """
BIOS Entry Standard BIOS vector
BIOPHREAD Entry BetterCP/M vector extensions
BIOBOOT Private Boot and character routing
BIOHOME Private Disk operations and deblocking
BIOLSTST Private List, translation and monitor reset
BIO_DRIVE Private BIOS variables
PL_INIT Private Hardware and checked reload
IO_CAPS Private Capabilities, raw console and monitor binding
Z_CRC Private CRC and return state"""),
    ("system/fileloader", "LY_FILE", """
FL_OPEN Private Stream loader and names
FL_FCB Private Stream FCB and scratch hook"""),
    ("z80pack/tables", "LY_TAB", """
ZDPH0 Visible Four DPH and logical binding pairs
ZALV Visible Active allocation vector
ZCSV Visible Four checksum vectors"""),
]


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def audit(root):
    build = root / 'build'
    platform = build / 'z80pack'
    ctx = read(build / 'profile/context.json')
    result = read(platform / 'resident-rsx-results.json')
    contract = read(platform / 'resident-rsx-contract.json')
    version = read(root / 'profile-state.json')['source']['revision']
    check(ctx['profile'] == result['profile'] == 'cpmsim-fullram' and ctx['checked']
          and contract['compatibility_id'] == result['compatibility_id']
          and contract['source_revision'] == version, 'wrong profile or mixed builds')
    check(sha(build / 'profile/layout.inc') == ctx['layout_sha256']
          == contract['contract']['layout_sha256'], 'layout mismatch')
    s = ctx['symbols']
    check((s['LY_HIST'] - s['LY_TPA'], s['LY_SYS'] - s['LY_HIST'],
           s['LY_DIR'] - s['LY_RSTA'], s['LY_BUF'] - s['LY_DIR'],
           s['LY_RAMEND'] - s['LY_BUF']) == (3, 204, 41, 128, 1024),
          'review fixed reservations before reusing this classification')
    rows, binaries = [], []
    cursor = s['LY_TPA']

    def add(end, kind, name, labels=()):
        nonlocal cursor
        check(cursor < end <= 65536, f'invalid span for {name} at {cursor:04X}')
        rows.append((cursor, end, kind, name, labels))
        cursor = end

    add(s['LY_HIST'], 'Entry', 'CALL 5 jump')
    add(s['LY_SYS'] - 12, 'Private', 'Default history')
    add(s['LY_SYS'], 'Private', 'PD2 directory')
    for stem, origin, parts in PARTS:
        binary = (build / stem).with_suffix('.bin')
        digest = sha(binary)
        expected = (result['component_hashes'][binary.name] if binary.parent == platform
                    else result['upstream_hashes'][binary.relative_to(root).as_posix()])
        check(digest == expected, f'{stem} differs from checked resident result')
        base = s[origin]
        size = binary.stat().st_size
        end = base + size
        check(cursor == base, f'gap or overlap before {stem}, review the map')
        # z80asm Release 2.1 source column begins at offset 32. Ignore
        # equates and comments. A terminal label owns no bytes.
        labels = {}
        for line in binary.with_suffix('.lst').read_text().splitlines():
            match = re.match(r'^([0-9a-fA-F]{4}) .{27}\s*(\w+):', line)
            if match:
                address, label = int(match[1], 16), match[2]
                check(base <= address <= end and label not in labels, f'bad label {label}')
                labels[label] = address
        if stem == 'z80pack/bios':
            check(labels['BIOPHREAD'] - base == 17 * 3 and
                  labels['BIOBOOT'] - base == 25 * 3, 'review BIOS vector size')
        if stem == 'z80pack/tables':
            check([labels[k] - base for k in ('ZDPH0', 'ZDPH1', 'ZDPH2', 'ZDPH3',
                  'ZALV', 'ZCSV')] == [0, 80, 160, 240, 320, 448] and size == 576,
                  'review published table layout')
        starts = []
        for item in parts.strip().splitlines():
            symbol, kind, name = item.split(' ', 2)
            starts.append((base if symbol == '-' else labels[symbol], kind, name))
        check(starts[0][0] == base, f'{stem} missing leading bytes')
        for (start, kind, name), stop in zip(starts, [a[0] for a in starts[1:]] + [end]):
            group = [(a, k) for k, a in labels.items() if start <= a < stop]
            add(stop, kind, name, group)
        binaries.append((stem, size, digest, [k for k, a in labels.items() if a == end]))
    check(cursor == s['LY_RSTA'], 'table length changed')
    add(s['LY_DIR'], 'Private', 'Active RSX reconstruction state')
    add(s['LY_BUF'], 'Visible', 'Directory buffer')
    add(s['LY_RAMEND'], 'Private', 'Sector and overlay workspace')
    check(cursor == 65536 and s['LY_CFG'] == s['LY_BUF'], 'unexpected RAM ceiling or overlay')
    totals = Counter()
    for start, stop, kind, _, _ in rows:
        totals[kind] += stop - start
    print('# cpmsim-fullram placement ledger\n')
    print(f"- Source `{version}`")
    print(f"- Checked build ID `{result['compatibility_id']}`")
    print(f"- Assembler SHA-256 `{contract['contract']['assembler_sha256']}`\n")
    print('Generated by `tools/audit_banked_memory.py`. Addresses are inclusive. '
          'Placement is a proposal for the [Stage 2 audit](../../2.0-MEMORY-AUDIT.md).\n')
    print('| Range | Bytes | Placement | Current use |\n| --- | ---: | --- | --- |')
    for start, stop, kind, name, _ in rows:
        print(f'| `{start:04X}–{stop-1:04X}` | {stop-start:,} | {kind} | {name} |')
    span = sum(totals.values())
    print(f'| **Total** | **{span:,}** | | |\n')
    print(' · '.join(f'{k} {v:,} B' for k, v in sorted(totals.items())))
    print('\n## Conditional common memory budget\n')
    print('Assume one copy of all Visible data and the Entry jumps. '
          'This leaves the following space for all other common costs.\n')
    print('| KiB TPA | Top allowance | After Entry and Visible |\n| ---: | ---: | ---: |')
    for kib in (60, 61, 62):
        limit = 65536 - 256 - kib * 1024
        print(f"| {kib} | {limit:,} | {limit-totals['Entry']-totals['Visible']:,} |")
    print('\n## Resident binaries\n')
    print('| Build path | Bytes | SHA-256 | End labels |\n| --- | ---: | --- | --- |')
    for stem, size, digest, terminal in binaries:
        print(f"| `{stem}.bin` | {size:,} | `{digest}` | {', '.join(terminal)} |")
    print('\n## Listing index\n')
    print('Each label inherits the placement of its range. '
          'Aliases and branch targets have no separate size charge.')
    for start, stop, kind, name, labels in rows:
        if labels:
            print(f'\n### {start:04X}–{stop-1:04X} · {name} · {kind}\n')
            print(' · '.join(f'`{a:04X} {k}`' for a, k in labels))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path, help='prepared cpmsim-fullram z80pack root')
    audit(parser.parse_args().workspace.resolve())
