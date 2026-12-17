#!/usr/bin/env python3
"""Pack z80pack immutable inputs and publish their exact address map."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

from system_layout import LAYOUT, PAIRED_XSUB

ROOT = Path(__file__).resolve().parents[1]
OWNERSHIP = ROOT / "metadata/rom-ram-ownership.tsv"
ROM_BASE = 0xDF00
ROM_END = 0x10000
# Unrelocated 1.x input split. The three boot-written RSX operands are mutable.
EXPECTED_IMMUTABLE = 5483 if PAIRED_XSUB else 5488
EXPECTED_MUTABLE = 886


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def mutable_ranges() -> list[tuple[int, int, str]]:
    with OWNERSHIP.open(newline="", encoding="ascii") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    ranges = []
    for row in rows:
        if row["platform"] not in ("all", "z80pack"):
            continue
        if row["disposition"] != "relocate to ROM-profile RAM":
            continue
        ranges.append((int(row["current_start"], 16),
                       int(row["current_end"], 16) + 1, row["object"]))
    return sorted(ranges)


def component_inputs(z80pack_build: Path) -> tuple[tuple[str, int, Path], ...]:
    return (
        ("gateway", LAYOUT["SYSTEM"], z80pack_build / "gateway.bin"),
        ("bdos", LAYOUT["BDOS"], ROOT / "build/bdos/bdos.bin"),
        ("extensions", LAYOUT["EXTENSIONS"], z80pack_build / "extensions.bin"),
        ("disk", LAYOUT["DISK"], z80pack_build / "disk.bin"),
        ("bios", LAYOUT["BIOS"], z80pack_build / "bios.bin"),
        ("fileloader", LAYOUT["FILE"], ROOT / "build/system/fileloader.bin"),
        ("tables", LAYOUT["TABLES"], z80pack_build / "tables.bin"),
    )


def immutable_fragments(base: int, data: bytes,
                        mutable: list[tuple[int, int, str]]) -> tuple[list[tuple[int, bytes]], list[str]]:
    end = base + len(data)
    mask = bytearray(len(data))
    owners = []
    for start, stop, owner in mutable:
        left, right = max(base, start), min(end, stop)
        if left >= right:
            continue
        for index in range(left - base, right - base):
            if mask[index]:
                raise ValueError(f"overlapping mutable ownership at {base + index:04X}h")
            mask[index] = 1
        owners.append(owner)
    fragments = []
    index = 0
    while index < len(data):
        while index < len(data) and mask[index]:
            index += 1
        first = index
        while index < len(data) and not mask[index]:
            index += 1
        if first < index:
            fragments.append((base + first, data[first:index]))
    return fragments, owners


# Keep the three instruction slots intact, including across relative branches.
# Their RAM-link values serve only as checked inputs to the ROM linker.
RSX_SITES = {
    "rsx-stack-target": ("RX_STACK", 0x31, LAYOUT["HISTORY"] - 3),
    "rsx-call-target": ("RX_CALL", 0xCD, LAYOUT["RSX"]),
    "rsx-service-target": ("RX_BASE", 0xCD, LAYOUT["RSX"]),
}


def rsx_trampolines(extensions, origin, symbols):
    with (ROOT / "metadata/rom-profile-ram-z80pack.tsv").open(encoding="ascii") as f:
        targets = {r["source_object"]: int(r["ram_start"], 16)
                   for r in csv.DictReader(f, delimiter="\t") if r["kind"] == "object"}
    code = bytearray()
    sites = []
    for owner, (symbol, opcode, default) in RSX_SITES.items():
        operand = symbols[symbol]
        fragment, = [f for f in extensions["fragments"]
                     if f["source_start"] < operand and operand + 2 <= f["source_end"]]
        packed = fragment["rom_start"] + operand - fragment["source_start"]
        target = targets[owner]
        sites.append(dict(owner=owner, source_operand=operand, packed_operand=packed,
                          entry=origin+len(code), ram_word=target,
                          opcode=opcode, default=default))
        word = target.to_bytes(2, "little")
        if symbol == "RX_STACK":
            # JP here (never CALL on the old stack), LD SP,(nn), JP continuation.
            code += b"\xed\x7b" + word + b"\xc3" + (packed+2).to_bytes(2, "little")
        else:
            # CALL here, PUSH HL / LD HL,(nn) / EX (SP),HL / RET.
            # The helper sees the original HL, flags and caller's return frame.
            code += b"\xe5\x2a" + word + b"\xe3\xc9"
    return code, sites


def build(z80pack_build: Path, artifacts: Path, output: Path) -> dict[str, object]:
    listing = (z80pack_build / "extensions.lst").read_text(encoding="latin-1")
    symbols = {name: int(addr, 16) for addr, name in re.findall(
        r"^([0-9a-fA-F]{4}) +=.*?\b(RX_STACK|RX_CALL|RX_BASE)\s+EQU\b", listing, re.M)}
    mutable = mutable_ranges()
    image = bytearray(b"\xFF" * (ROM_END - ROM_BASE))
    cursor = ROM_BASE
    components = []
    immutable_total = 0
    mutable_total = 0
    for name, base, path in component_inputs(z80pack_build):
        data = path.read_bytes()
        fragments, owners = immutable_fragments(base, data, mutable)
        link_bytes = 0
        if name == "extensions":
            words = {owner: (start, stop) for start, stop, owner in mutable
                     if owner in RSX_SITES}
            for owner, (symbol, opcode, default) in RSX_SITES.items():
                pos = symbols[symbol]
                if (words[owner] != (pos, pos+2) or
                        data[pos-base-1:pos-base+2] != bytes([opcode]) + default.to_bytes(2, "little")):
                    raise ValueError(f"{owner}: unexpected instruction or ownership")
                link_bytes += 2
            fragments, _ = immutable_fragments(base, data, [r for r in mutable if r[2] not in words])
        component = {
            "name": name,
            "source_base": base,
            "source_bytes": len(data),
            "source_sha256": digest(data),
            "mutable_owners": owners,
            "fragments": [],
        }
        for source, fragment in fragments:
            start, end = cursor, cursor + len(fragment)
            if end > ROM_END:
                raise ValueError(f"{name} exceeds protected ROM")
            image[start - ROM_BASE:end - ROM_BASE] = fragment
            component["fragments"].append({
                "source_start": source,
                "source_end": source + len(fragment),
                "rom_start": start,
                "rom_end": end,
                "bytes": len(fragment),
                "sha256": digest(fragment),
            })
            cursor = end
            immutable_total += len(fragment)
        component["immutable_bytes"] = sum(
            fragment["bytes"] for fragment in component["fragments"])
        component["link_operand_bytes"] = link_bytes
        component["immutable_bytes"] -= link_bytes
        immutable_total -= link_bytes
        component["mutable_bytes"] = len(data) - component["immutable_bytes"]
        mutable_total += component["mutable_bytes"]
        components.append(component)
    if immutable_total != EXPECTED_IMMUTABLE:
        raise ValueError(
            f"packed immutable source is {immutable_total} bytes; expected {EXPECTED_IMMUTABLE}")
    if mutable_total != EXPECTED_MUTABLE:
        raise ValueError(
            f"classified mutable source is {mutable_total} bytes; expected {EXPECTED_MUTABLE}")

    segments = []
    for name, filename in (("ram-template", "ram-init.bin"),
                           ("cold-initializer", "cold-init.bin")):
        data = (artifacts / filename).read_bytes()
        start, end = cursor, cursor + len(data)
        if end > ROM_END:
            raise ValueError(f"{name} exceeds protected ROM")
        image[start - ROM_BASE:end - ROM_BASE] = data
        segments.append({"name": name, "rom_start": start, "rom_end": end,
                         "bytes": len(data), "sha256": digest(data)})
        cursor = end

    code, sites = rsx_trampolines(next(c for c in components if c["name"] == "extensions"), cursor, symbols)
    if cursor + len(code) > ROM_END:
        raise ValueError("RSX trampolines exceed protected ROM")
    image[cursor-ROM_BASE:cursor-ROM_BASE+len(code)] = code
    segments.append(dict(name="rsx-trampolines", rom_start=cursor, rom_end=cursor+len(code),
                         bytes=len(code), sha256=digest(code)))
    cursor += len(code)
    manifest: dict[str, object] = {
        "rsx_trampolines": sites,
        "base": ROM_BASE,
        "end": ROM_END,
        "bytes": len(image),
        "sha256": digest(bytes(image)),
        "executable": False,
        "relocation_status": "absolute resident references remain linked to the RAM layout",
        "immutable_source_bytes": immutable_total,
        "mutable_source_bytes": mutable_total,
        "components": components,
        "segments": segments,
        "candidate_entry_inputs": {
            "template": segments[0]["rom_start"],
            "cold_initializer": segments[1]["rom_start"],
            "bdos": next(
                fragment["rom_start"] for component in components
                if component["name"] == "bdos" for fragment in component["fragments"]
                if fragment["source_start"] == LAYOUT["BDOS"]),
        },
        "used_bytes": cursor - ROM_BASE,
        "spare_bytes": ROM_END - cursor,
        "padding_byte": 0xFF,
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "rom-pack.bin").write_bytes(image)
    (output / "rom-pack.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="ascii")
    print(f"ROM packing artifact: {manifest['used_bytes']} used, "
          f"{manifest['spare_bytes']} spare; {manifest['sha256']}")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--z80pack-build", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.z80pack_build.resolve(), args.artifacts.resolve(), args.output.resolve())


if __name__ == "__main__":
    main()
