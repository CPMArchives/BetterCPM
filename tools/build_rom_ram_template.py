#!/usr/bin/env python3
"""Build the z80pack ROM profile's deterministic RAM initialization template."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

from build_rom_pack import component_inputs, immutable_fragments, mutable_ranges
from system_layout import LAYOUT

ROOT = Path(__file__).resolve().parents[1]
RAM_MAP = ROOT / "metadata/rom-profile-ram-z80pack.tsv"
RAM_BASE = LAYOUT["TPA"]


def read_map() -> list[dict[str, str]]:
    with RAM_MAP.open(newline="", encoding="ascii") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def current_image(z80pack_build: Path) -> tuple[bytearray, int]:
    """Measure the same mutable ranges the ROM packer removes from each input."""
    image = bytearray(LAYOUT["RAM_END"] - RAM_BASE)
    mutable = mutable_ranges()
    immutable_bytes = 0
    for _, address, path in component_inputs(z80pack_build):
        data = path.read_bytes()
        offset = address - RAM_BASE
        image[offset:offset + len(data)] = data
        fragments, _ = immutable_fragments(address, data, mutable)
        immutable_bytes += sum(len(fragment) for _, fragment in fragments)
    return image, immutable_bytes


def put_word(data: bytearray, offset: int, value: int) -> None:
    data[offset:offset + 2] = bytes((value & 0xFF, value >> 8))


def fix_disk_table_pointers(template: bytearray, target: int,
                            directory: int) -> list[dict[str, int]]:
    """Relocate the four live DPH pointer quartets inside their 576-byte object."""
    table = target - RAM_BASE
    alv = target + 320
    csv_base = target + 448
    fixups = []
    for drive in range(4):
        record = table + drive * 80
        values = (
            (8, directory),
            (10, target + drive * 80 + 17),
            (12, csv_base + drive * 32),
            (14, alv),
        )
        for field, value in values:
            put_word(template, record + field, value)
            fixups.append({"offset": drive * 80 + field, "value": value})
    return fixups


def build(z80pack_build: Path) -> tuple[bytes, dict[str, object]]:
    rows = read_map()
    end = max(int(row["ram_end"], 16) for row in rows) + 1
    template = bytearray(end - RAM_BASE)
    current, immutable_source_bytes = current_image(z80pack_build)
    directory = next(int(row["ram_start"], 16) for row in rows
                     if row["source_object"] == "directory-buffer")
    copied = []
    fixups: list[dict[str, int]] = []
    for row in rows:
        start = int(row["ram_start"], 16)
        size = int(row["bytes"])
        destination = start - RAM_BASE
        policy = row["init_policy"]
        if policy in ("zero", "runtime"):
            if row["template_start"] != "none":
                raise ValueError(f"{row['entry']}: {policy} policy has a template source")
            continue
        if policy not in ("copy", "copy-fixup"):
            raise ValueError(f"{row['entry']}: unknown initialization policy {policy}")
        source = int(row["template_start"], 16)
        source_offset = source - RAM_BASE
        template[destination:destination + size] = current[source_offset:source_offset + size]
        copied.append(row["entry"])
        if policy == "copy-fixup":
            if row["entry"] != "live-disk-tables":
                raise ValueError(f"{row['entry']}: no declared pointer-fixup implementation")
            fixups.extend(fix_disk_table_pointers(template, start, directory))
    payload = bytes(template)
    boundary = (end + 0xFF) & 0xFF00
    rom_capacity = 0x10000 - boundary
    rom_used = len(payload) + immutable_source_bytes
    if rom_used > rom_capacity:
        raise ValueError(
            f"RAM template plus immutable source requires {rom_used} ROM bytes; "
            f"boundary permits {rom_capacity}")
    manifest: dict[str, object] = {
        "base": RAM_BASE,
        "end": end,
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "copied": copied,
        "fixups": fixups,
        "immutable_source_bytes": immutable_source_bytes,
        "rom_capacity": rom_capacity,
        "rom_spare_before_initializer": rom_capacity - rom_used,
        "rom_used_before_initializer": rom_used,
    }
    return payload, manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--z80pack-build", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload, manifest = build(args.z80pack_build.resolve())
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    (output / "ram-init.bin").write_bytes(payload)
    (output / "ram-init.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="ascii")
    print(f"ROM RAM template: {len(payload)} bytes; "
          f"conservative ROM spare {manifest['rom_spare_before_initializer']} bytes; "
          f"{manifest['sha256']}")


if __name__ == "__main__":
    main()
