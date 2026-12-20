"""Check the same linear profiles, packed DPBs and refusal paths on both editions."""
from pathlib import Path
from struct import pack
from build_fdf_catalog import catalogue_payload
from fdf_format import select_fdf
from fdf_v1 import parse, serialize, read_fdb, FDFError
from fdfdecomp import decompile

source = Path(__file__).resolve().parents[1] / 'metadata/DISK.FDF'
profiles = {
    'HD512': (8519680, 512, 64,5,31,1,2047,511,240,0,0,16),
    'HD1K': (8388608, 512, 64,5,31,1,2043,1023,255,0,0,2),
    'Z80HD': (4177920, 128, 128,4,15,0,2039,1023,255,255,0,0),
    'Z80HDB': (536870912, 128, 16384,7,127,7,32767,8191,255,255,0,0),
}


def main():
    data = catalogue_payload(all_media=True)
    assert serialize(parse(decompile(data))) == data
    entries = {d.ident:d.format for d in read_fdb(data).descriptors}
    for name, (capacity,size,*dpb) in profiles.items():
        fmt = select_fdf(source,name)
        assert fmt.image_bytes == capacity and fmt.sector_bytes == size
        assert entries[name].lba_sectors == fmt.lba_sectors == capacity // size
        assert fmt.block_binding(15) == pack('<BHBBBHHBBHH',15,*dpb).ljust(64,b'\0')
        assert fmt.raw_record_map() == tuple(range(fmt.spt))
        try:
            fmt.binding(1)
        except ValueError:
            pass
        else:
            raise AssertionError('floppy binding accepted '+name)
    text = decompile(serialize((entries['HD512'],)))
    for bad in ('LBA_SECTORS 0','LBA_SECTORS 16641','LBA_SECTORS 4294967296',
                'LBA_SECTORS 16640\nSIDES 1'):
        try:
            parse(text.replace('LBA_SECTORS 16640',bad))
        except FDFError:
            continue
        raise AssertionError(bad)
    print('PASS: four linear formats, binary round trip, capacities, DPBs and floppy refusal')


if __name__ == '__main__':
    main()
