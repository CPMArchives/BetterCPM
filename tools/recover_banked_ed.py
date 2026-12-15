#!/usr/bin/env python3
"""Make a new CCS trial disk with a candidate length for one unclosed ED work file."""
import argparse
from pathlib import Path
import re

import fdf_format

CATALOG = Path(__file__).resolve().parents[1]/'metadata/DISK.FDF'
CCS = 'California Computer Systems (40T, DS, DD, 332K)'


def candidate(image, work):
    """Infer an RC only for the first extent of padded, plain text."""
    match = re.fullmatch(r'([0-9]{1,2}):([A-Za-z0-9_-]{1,8})\.\$\$\$', work)
    if not match or int(match[1]) > 31:
        raise ValueError("specify the user and ED work file, e.g. '31:CASE.$$$'")
    target = bytes([int(match[1])])+match[2].upper().ljust(8).encode()+b'$$$'
    fmt = fdf_format.select_fdf(CATALOG, CCS)
    if (len(image), fmt.dsm, fmt.drm, fmt.block_bytes, fmt.exm) != (fmt.image_bytes, 165, 63, 2048, 1):
        raise ValueError('expected the Banked cpmsim CCS drive B format')
    slots = fmt.raw_record_map()

    def offset(record):
        track, logical = divmod(fmt.reserved_records+record, fmt.spt)
        return track*fmt.raw_track_bytes+slots[logical]*128

    found = None
    owners = set()
    for i in range(fmt.drm+1):
        pos = offset(i//4)+32*(i%4)
        entry = image[pos:pos+32]
        if entry[0] == 0xe5:
            continue
        if entry[0] > 31:
            raise ValueError('unexpected directory user')
        for block in entry[16:]:
            if block:
                if block > fmt.dsm or block in owners:
                    raise ValueError('invalid or shared allocation block')
                owners.add(block)
        if bytes(c & 127 for c in entry[:12]) != target:
            continue
        if found is not None or entry[:12] != target or any(entry[12:16]):
            raise ValueError('requires one unflagged first extent with zero records')
        found = pos
    if found is None:
        raise ValueError('no matching work file')
    blocks = image[found+16:found+32].rstrip(b'\0')
    if not 1 <= len(blocks) <= 8 or 0 in blocks:
        raise ValueError('requires a dense allocation of 1 to 8 blocks')
    data = b''.join(image[start:start+128] for block in blocks
                    for start in map(offset, range(block*16, block*16+16)))
    end = data.find(b'\x1a')
    if end <= 0 or end%128 == 0 or end//2048 != len(blocks)-1:
        raise ValueError('no CP/M text terminator in the final block')
    if any(c not in (9, 10, 13) and not 32 <= c <= 126 for c in data[:end]):
        raise ValueError('expected plain ASCII text')
    count = end//128+1
    if data[end:count*128].strip(b'\x1a') or data[count*128:].strip(b'\xe5\0'):
        raise ValueError('ambiguous padding or residual data')
    output = bytearray(image)
    output[found+15] = count
    return bytes(output), count


def recover(source, work, destination):
    output, count = candidate(source.read_bytes(), work)
    with destination.open('xb') as stream:
        stream.write(output)
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='offline copy of the trial B disk')
    parser.add_argument('work', help="quote the work name, e.g. '31:CASE.$$$'")
    parser.add_argument('destination', type=Path, help='new image, must not already exist')
    args = parser.parse_args()
    try:
        count = recover(args.source, args.work, args.destination)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f'Candidate of {count} records in {args.destination}. Verify the text before using it.')


if __name__ == '__main__':
    main()
