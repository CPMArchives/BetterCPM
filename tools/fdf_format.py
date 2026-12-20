"""Parse and normalize Montezuma-style DISK.FDF format definitions."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from fdf_v1 import SIZE_CODES, parse


@dataclass(frozen=True)
class FDFFormat:
    name: str
    spt: int
    bsh: int
    blm: int
    exm: int
    dsm: int
    drm: int
    al0: int
    al1: int
    cks: int
    off: int
    physical_sectors: int
    size_code: int
    cylinders: int
    flags: int
    sector_ids: tuple[int, ...]
    boot_psectors: int | None = None
    boot_secsize: int | None = None
    boot_encoding: str | None = None
    boot_sector_ids: tuple[int, ...] | None = None

    lba_sectors: int | None = None

    @property
    def sector_bytes(self) -> int:
        return 128 << self.size_code

    @property
    def sides(self) -> int:
        return 2 if self.flags & 0x60 else 1

    @property
    def raw_tracks(self) -> int:
        if self.lba_sectors is not None:
            return self.lba_sectors // self.physical_sectors
        return self.cylinders * self.sides

    @property
    def raw_track_bytes(self) -> int:
        return self.physical_sectors * self.sector_bytes

    @property
    def image_bytes(self) -> int:
        return self.raw_tracks * self.raw_track_bytes

    @property
    def block_bytes(self) -> int:
        return 128 << self.bsh

    @property
    def reserved_records(self) -> int:
        return self.spt * self.off

    @property
    def directory_blocks(self) -> int:
        return bin(self.al0 << 8 | self.al1).count("1")

    def binding(self, physical_drive: int) -> bytes:
        if not 0 <= physical_drive < 16:
            raise ValueError("physical drive must be 0..15")
        result = bytearray(64)
        result[0] = physical_drive
        result[1:3] = self.spt.to_bytes(2, "little")
        result[3:6] = bytes((self.bsh, self.blm, self.exm))
        result[6:8] = self.dsm.to_bytes(2, "little")
        result[8:10] = self.drm.to_bytes(2, "little")
        result[10:12] = bytes((self.al0, self.al1))
        result[12:14] = self.cks.to_bytes(2, "little")
        result[14:16] = self.off.to_bytes(2, "little")
        if self.lba_sectors is not None:
            raise ValueError("linear media need a block driver, never a floppy binding")
        result[16:20] = bytes((self.cylinders, self.physical_sectors,
                               self.size_code, self.flags))
        result[20:20 + len(self.sector_ids)] = bytes(self.sector_ids)
        result[61] = int(self.boot_psectors is not None)
        return bytes(result)

    def block_binding(self, physical_drive: int) -> bytes:
        if self.lba_sectors is None or not 0 <= physical_drive < 16:
            raise ValueError("invalid linear binding")
        import struct
        return struct.pack("<BHBBBHHBBHH", physical_drive, self.spt, self.bsh,
                           self.blm, self.exm, self.dsm, self.drm, self.al0,
                           self.al1, self.cks, self.off).ljust(64, b"\0")

    def raw_record_map(self) -> tuple[int, ...]:
        """Map each 128-byte logical record in a track to a raw record slot."""
        records_per_sector = 1 << self.size_code
        if self.spt != self.physical_sectors * records_per_sector:
            raise ValueError(f"{self.name}: mixed/cylinder SPT needs an explicit size map")
        if self.lba_sectors is not None:
            return tuple(range(self.spt))
        ordered = sorted(self.sector_ids)
        if len(ordered) != self.physical_sectors or len(set(ordered)) != len(ordered):
            raise ValueError(f"{self.name}: invalid or duplicate sector IDs")
        slots = {sector_id: index for index, sector_id in enumerate(ordered)}
        mapping = []
        for sector_id in self.sector_ids:
            base = slots[sector_id] * records_per_sector
            mapping.extend(base + quarter for quarter in range(records_per_sector))
        return tuple(mapping)


def parse_fdf(path: Path) -> tuple[FDFFormat, ...]:
    lines = path.read_text(encoding="ascii").splitlines()
    formats: list[FDFFormat] = []
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        index += 1
        if not line.startswith("*"):
            continue
        name = line[1:].strip()
        if index + 1 >= len(lines):
            raise ValueError(f"{path}: incomplete definition for {name}")
        fields = tuple(int(value.strip()) for value in lines[index].split(","))
        index += 1
        if len(fields) != 14:
            raise ValueError(f"{path}: {name} has {len(fields)} fields, expected 14")
        sector_ids = tuple(int(value.strip()) for value in lines[index].split(","))
        index += 1
        if len(sector_ids) != fields[10]:
            raise ValueError(f"{path}: {name} sector table length mismatch")
        formats.append(FDFFormat(name, *fields, sector_ids))
    return tuple(formats)


def select_fdf(path: Path, name: str) -> FDFFormat:
    wanted = name.casefold()
    text = path.read_text(encoding="ascii")
    first = next((line.strip() for line in text.splitlines()
                  if line.strip() and not line.lstrip().startswith("#")), "")
    if first.upper().startswith("FDF_VERSION"):
        # Long-standing launcher and builder names remain valid.
        aliases = {"california computer systems (40t, ds, dd, 332k)": "mmf017",
                   "montezuma micro 80t ds data (80t, ds, dd, 800k)": "mmi008"}
        wanted = aliases.get(wanted, wanted)
        formats = parse(text, str(path))
        # Older CLI invocations can use long historical names from the format
        # inventory. Native IDs and descriptions take precedence.
        if not any(wanted in (f.ident.casefold(), f.description.casefold()) for f in formats):
            inventory = path.parent.parent / "packaging/1.0/montezuma-formats.tsv"
            if inventory.is_file():
                with inventory.open(encoding="utf-8") as stream:
                    for row in csv.DictReader(stream, delimiter="\t"):
                        if row["Format"].casefold() == wanted:
                            wanted = row["ID"].casefold()
                            break
        for f in formats:
            if wanted not in (f.ident.casefold(), f.description.casefold()):
                continue
            if f.lba_sectors is not None:
                return FDFFormat(f.ident, f.spt, f.bsh, f.blm, f.exm, f.dsm, f.drm,
                                 f.al0, f.al1, f.cks, f.off, f.spt*128//f.secsize,
                                 SIZE_CODES[f.secsize], 0, 0, (), lba_sectors=f.lba_sectors)
            if f.logical_track != "SURFACE" or f.sector_sizes is not None:
                raise ValueError(f"{f.ident}: this image builder requires uniform surface tracks")
            flags = ((0x80 if f.encoding == "MFM" else 0) | (0x40 if f.sides == 2 else 0)
                     | (0x10 if f.invert else 0) | (8 if f.sector_id_mode == "CONTINUOUS" else 0)
                     | (4 if f.track_id_mode == "CONTINUOUS" else 0)
                     | (2 if f.side_order == "SIDE_MAJOR" else 0)
                     | (1 if f.side1_direction == "REVERSE" else 0))
            return FDFFormat(name, f.spt, f.bsh, f.blm, f.exm, f.dsm, f.drm,
                             f.al0, f.al1, f.cks, f.off, f.psectors,
                             (f.secsize // 128).bit_length()-1, f.cylinders, flags, f.sector_ids,
                             f.boot_psectors, f.boot_secsize, f.boot_encoding, f.boot_sector_ids)
        raise ValueError(f"BetterCP/M catalogue format not found: {name}")
    matches = [item for item in parse_fdf(path) if item.name.casefold() == wanted]
    if len(matches) != 1:
        raise ValueError(f"DISK.FDF format not found: {name}")
    return matches[0]
