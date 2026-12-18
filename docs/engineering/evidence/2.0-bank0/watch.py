"""Read-only cpmsim witness for Bank 0. Build only in a private source copy."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

import check_banked_integration as test
from check_banked_modules import expected_profiles
from check_banked_calls import check

def instrument(work, source):
    tree = work/'source'
    for folder in ('z80core', 'iodevices', 'cpmsim/srcsim', 'cpmsim/srctools'):
        shutil.copytree(source/folder, tree/folder)
    mem = tree/'cpmsim/srcsim/simmem.h'
    text = mem.read_text()
    for func in ('memwrt', 'memrdr', 'dma_write', 'dma_read'):
        start = text.index('{', text.index(' '+func+'(WORD addr'))+1
        text = text[:start]+'''
    extern void bank0_record(unsigned);
    if (selbnk == 0 && addr < 0x8000) bank0_record(addr);
''' + text[start:]
    mem.write_text(text)
    with mem.with_suffix('.c').open('a') as out:
        out.write(r"""
#include <stdio.h>
int bank0_live;
void bank0_record(unsigned addr) {
    static unsigned char seen[32768];
    static FILE *stream;
    if (!bank0_live || seen[addr]) return;
    seen[addr] = 1;
    if (!stream) stream = fopen("private.trace", "w");
    if (!stream || fprintf(stream,"%04x\n",addr)<0) exit(82);
}
""")
    _, cpu, _ = test.simulators(work, tree, """
    extern int bank0_live;
    if (bc_bank == 0 && bc_pc == 0x1e00) bank0_live = 1;
""")
    return cpu

def ranges(touched):
    spans = []
    for addr in sorted(touched):
        if spans and addr == spans[-1][1]+1:
            spans[-1][1] = addr
        else:
            spans.append([addr,addr])
    return [f'{a:04X}-{b:04X}' for a,b in spans]

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('source', 'profile', 'images', 'trial'):
        p.add_argument('--'+key, type=Path, required=True)
    args = p.parse_args()
    args.assembler = shutil.which('z80asm')
    args.transcripts = None
    result = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cpu = instrument(root, args.source)
        for key in sorted(expected_profiles()):
            row = result[key] = {}
            for kind, folder in [('baseline',args.images), ('relocated',args.trial)]:
                run = root/kind/key
                run.parent.mkdir(parents=True, exist_ok=True)
                trace = test.trial(run, args, folder/key, cpu, 'live')
                accessed = {int(address,16) for address in (run/'private.trace').read_text().splitlines()}
                hits = accessed.intersection(range(0x4a00,0x4ac7))
                check(bool(hits) == (kind == 'relocated'), 'buffer activity')
                row[kind] = dict(trace=trace, touched=len(accessed),
                                 loader_page_access=ranges(accessed.intersection(range(0x4900,0x4c00))))
            check(row['baseline']['trace'] == row['relocated']['trace'], 'console changed')
    print(json.dumps(result, indent=2))
