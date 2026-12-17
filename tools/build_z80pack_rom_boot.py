#!/usr/bin/env python3
"""Connect the relocated z80pack ROM image to cold boot and its reloader."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from build_ccp import LINK_BASE as CCP_LINK_BASE, SOURCE as CCP_SOURCE, assemble
from build_rom_pack import RSX_SITES
from build_rom_reference_inventory import (
    DELTAS, SHIFTED_SYMBOLS, listing_context, live_target_ranges,
    relocation_offsets, resolve_target,
)
from system_layout import LAYOUT, expand_layout

ROOT = Path(__file__).resolve().parents[1]
RELOADER_SOURCE = ROOT / "src/platform/trs80m4/ccprelod.mac"
ROM_BOOT = ROOT / "src/platform/z80pack/romboot.mac"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def z80pack_reloader_source(text: str, *, rom_profile=False) -> str:
    if rom_profile:
        if text.count("CR_DIRECT EQU 0") != 1:
            raise ValueError("missing or ambiguous cpmsim reloader switch")
        text = text.replace("CR_DIRECT EQU 0", "CR_DIRECT EQU 1")
        # Raw cpmsim records 84..99 replace the two retired overlay slots.
        first = text.index("        LD DE,CR_PDSECT")
        last = text.index("        CALL Z,PW_BASE", first)
        text = (text[:first] + "        LD DE,84\n        LD B,16\n        CALL LY_DISK+15\n"
                + text[last:])
        text = text.replace("; @pds-sector-table@", "").replace("; @pds-fetch@", "")
        # ROM-profile MODBUF is not page aligned. Compare the full end address.
        first = text.index("        LD      A,H", text.index("CRRLOOP:"))
        last = text.index("        JR      NZ,CRRHAVE", first)
        text = text[:first] + """        PUSH HL
        PUSH DE
        LD DE,MODBUF+0200H
        OR A
        SBC HL,DE
        POP DE
        POP HL
""" + text[last:]
    first = text.index("        PUSH    HL\n", text.index("CRNEXT:"))
    last = text.index("\nCRFAIL:", first)
    return text[:first] + """        INC     A
        LD      (CRSLOT),A
        DEC     A
        ADD     A,A
        ADD     A,A
        ADD     A,108
        LD      E,A
        LD      D,0
        LD      B,4
        JP      LY_DISK+15
""" + text[last:]


def normalized(text: str) -> str:
    return text.replace("        CSEG\n        .PHASE  ",
                        "        ASEG\n        ORG     ").replace(
                            "        .DEPHASE\n", "")


def shifted_layout_source(text: str, delta: int) -> str:
    text = expand_layout(text)
    for symbol in SHIFTED_SYMBOLS:
        pattern = rf"^({symbol}\s+EQU\s+)0([0-9A-F]+)H(.*)$"

        def replace(match: re.Match[str]) -> str:
            return (f"{match.group(1)}0{int(match.group(2), 16) + delta:04X}H"
                    f"{match.group(3)}")

        text, count = re.subn(pattern, replace, text, count=1,
                              flags=re.MULTILINE)
        if count != 1:
            raise ValueError(f"could not shift exactly one {symbol} definition")
    return text


def intel_hex(data: bytes, base: int, entry: int) -> bytes:
    lines = []
    for offset in range(0, len(data), 16):
        chunk = data[offset:offset + 16]
        address = base + offset
        fields = bytes((len(chunk), address >> 8, address & 0xFF, 0)) + chunk
        checksum = (-sum(fields)) & 0xFF
        lines.append(":" + fields.hex().upper() + f"{checksum:02X}")
    eof = bytes((0, entry >> 8, entry & 0xFF, 1))
    lines.append(":" + eof.hex().upper() + f"{(-sum(eof)) & 0xFF:02X}")
    return ("\n".join(lines) + "\n").encode("ascii")


def relocate_ccp(pack: dict[str, object], assembler: Path,
                 rom: Path) -> dict[str, object]:
    baseline = (ROOT / "build/ccp/ccp.bin").read_bytes()
    module = (ROOT / "build/ccp/ccp-inner.rlm").read_bytes()
    source = normalized(CCP_SOURCE.read_text(encoding="ascii"))
    alternates = []
    with tempfile.TemporaryDirectory(prefix="bettercpm-rom-ccp-") as temporary:
        temporary_path = Path(temporary)
        for delta in DELTAS:
            alternate = assemble(
                assembler, shifted_layout_source(source, delta),
                temporary_path / f"ccp-{delta:04x}.bin",
                temporary_path / f"ccp-{delta:04x}.lst", CCP_LINK_BASE)
            alternates.append((alternate, delta))
    offsets = relocation_offsets(baseline, alternates, "ccp-external")
    magic, version, header_sectors, link, size, _allocation, _entry, count = (
        struct.unpack_from("<4sBBHHHHH", module))
    if (magic != b"BCM1" or version != 1 or link != CCP_LINK_BASE or
            module[header_sectors*512:] != baseline[:size] or any(baseline[size:])):
        raise ValueError("CCP module header does not identify the linked image")
    relocated = bytearray(baseline)
    internal = {
        struct.unpack_from("<H", module, 16 + index * 2)[0]
        for index in range(count)
    }
    if internal.intersection(offsets):
        raise ValueError("CCP internal and external relocation words overlap")
    live = live_target_ranges()
    references = []
    for offset in offsets:
        old = int.from_bytes(baseline[offset:offset + 2], "little")
        context = listing_context(
            ROOT / "build/ccp/ccp.lst", CCP_LINK_BASE + offset)
        kind, new, owners = resolve_target(
            pack, old, str(context["source"]), live)
        relocated[offset:offset + 2] = new.to_bytes(2, "little")
        references.append({
            "offset": offset, "operand": CCP_LINK_BASE + offset,
            "old_target": old, "new_target": new, "target_class": kind,
            "target_owners": owners, **context,
        })
    # The shipped carrier contains a compressed inner CCP and a relocatable
    # decoder. Reassemble both and the PDS worker with ROM links in isolation.
    # The uncompressed CCP must exactly reproduce the two-delta relocation.
    from build_rom_relocated_image import packed_entry
    links = {key: resolve_target(pack, LAYOUT[name], key, live)[1]
             for key, name in (("LY_BDOS", "BDOS"), ("LY_BIOS", "BIOS"),
                               ("LY_EXT", "EXTENSIONS"), ("LY_BUF", "MODULEBUF"))}
    links["LY_COMSTART"] = packed_entry(pack, "gateway", LAYOUT["SYSTEM"]+0x74)
    links["LY_FCB"] = resolve_target(pack, LAYOUT["FILE"]+109, "LY_FCB", live)[1]
    links["LY_LERR"] = resolve_target(pack, LAYOUT["EXTENSIONS"]-14, "LY_LERR", live)[1]
    links.update({RSX_SITES[site["owner"]][0]: site["ram_word"]
                  for site in pack["rsx_trampolines"]})
    with tempfile.TemporaryDirectory(prefix="bettercpm-rom-command-") as tmp:
        clone = Path(tmp)
        for folder in ("src", "tools", "metadata"):
            shutil.copytree(ROOT/folder, clone/folder)
        layout = clone/"src/system/layout.inc"
        text = layout.read_text()
        for symbol, value in links.items():
            text, n = re.subn(rf"^{symbol}\s+EQU[^\n]*", f"{symbol} EQU 0{value:04X}H", text, flags=re.M)
            if n != 1:
                raise ValueError("missing or duplicate command link: " + symbol)
        layout.write_text(text)
        subprocess.run([sys.executable, "-B", "tools/build_ccp.py", "--assembler", str(assembler)],
                       cwd=clone, check=True)
        if (clone/"build/ccp/ccp.bin").read_bytes() != relocated:
            raise ValueError("ROM CCP differs from independent external relocation")
        carrier = (clone/"build/ccp/ccp.rlm").read_bytes()
        worker = (clone/"build/pds/worker.bin").read_bytes()
        (rom/"rom-pds.bin").write_bytes(worker)
    (rom / "rom-ccp.rlm").write_bytes(carrier)
    result: dict[str, object] = {
        "bytes": len(carrier), "sha256": digest(carrier),
        "worker_sha256": digest(worker), "links": links,
        "source_sha256": digest(
            (ROOT / "build/ccp/ccp.rlm").read_bytes()),
        "external_reference_count": len(references),
        "internal_relocation_count": count,
        "unresolved_targets": 0, "references": references,
    }
    (rom / "rom-ccp.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="ascii")
    return result


def build(z80pack_build: Path, rom: Path, assembler: Path,
          raw_tracks: int, raw_slots: int) -> dict[str, object]:
    pack = json.loads((rom / "rom-pack.json").read_text(encoding="ascii"))
    relocated = json.loads(
        (rom / "rom-image.json").read_text(encoding="ascii"))
    baseline = (z80pack_build / "reloader.bin").read_bytes()
    source = normalized(z80pack_reloader_source(
        RELOADER_SOURCE.read_text(encoding="ascii"), rom_profile=True))
    alternates = []
    with tempfile.TemporaryDirectory(prefix="bettercpm-rom-reloader-") as temporary:
        temporary_path = Path(temporary)
        for delta in DELTAS:
            alternate = assemble(
                assembler, shifted_layout_source(source, delta),
                temporary_path / f"reloader-{delta:04x}.bin",
                temporary_path / f"reloader-{delta:04x}.lst", LAYOUT["RELOADER"])
            alternates.append((alternate, delta))
    offsets = relocation_offsets(baseline, alternates, "reloader")
    live = live_target_ranges()
    image = bytearray(baseline)
    references = []
    for offset in offsets:
        operand = LAYOUT["RELOADER"] + offset
        old = int.from_bytes(image[offset:offset + 2], "little")
        context = listing_context(z80pack_build / "reloader.lst", operand)
        kind, new, owners = resolve_target(
            pack, old, str(context["source"]), live)
        image[offset:offset + 2] = new.to_bytes(2, "little")
        references.append({
            "offset": offset, "operand": operand, "old_target": old,
            "new_target": new, "target_class": kind,
            "target_owners": owners, **context,
        })
    reloader = bytes(image)
    (rom / "rom-reloader.bin").write_bytes(reloader)
    (rom / "rom-reloader.json").write_text(json.dumps({
        "bytes": len(reloader), "sha256": digest(reloader),
        "source_sha256": digest(baseline), "reference_count": len(references),
        "unresolved_targets": 0, "references": references,
    }, indent=2, sort_keys=True) + "\n", encoding="ascii")
    ccp = relocate_ccp(pack, assembler, rom)

    entries = relocated["entries"]
    origin = int(pack["base"]) + int(pack["used_bytes"])
    links = (f"RB_ORIGIN EQU 0{origin:04X}H\n"
             f"RB_TRACKS EQU {raw_tracks}\n"
             f"RB_SLOTS EQU {raw_slots}\n"
             f"RB_TEMPLATE EQU 0{int(entries['ram_template']):04X}H\n"
             f"RB_BDOS EQU 0{int(entries['bdos']):04X}H\n"
             f"RB_INITIALIZER EQU 0{int(entries['cold_initializer']):04X}H\n"
             f"RB_BIOS_BOOT EQU 0{int(entries['bios_boot']):04X}H\n")
    boot_source = ROM_BOOT.read_text(encoding="ascii").replace(
        "        INCLUDE romboot.inc", links.rstrip())
    stub = assemble(assembler, boot_source, rom / "rom-boot-stub.bin",
                    rom / "rom-boot-stub.lst", origin)
    if len(stub) > int(pack["spare_bytes"]):
        raise ValueError("ROM cold entry exceeds accepted spare space")
    rom_image = bytearray((rom / "rom-image.bin").read_bytes())
    start = origin - int(pack["base"])
    rom_image[start:start + len(stub)] = stub
    payload = bytes(rom_image)
    (rom / "rom-boot.bin").write_bytes(payload)
    (rom / "rom-boot.hex").write_bytes(
        intel_hex(payload, int(pack["base"]), origin))
    manifest: dict[str, object] = {
        "base": int(pack["base"]), "end": int(pack["end"]),
        "bytes": len(payload), "sha256": digest(payload),
        "source_image_sha256": relocated["sha256"],
        "boot_integrated": True, "protected_xip_qualified": False,
        "entry": origin, "stub_bytes": len(stub),
        "spare_bytes": int(pack["spare_bytes"]) - len(stub),
        "bios_boot": int(entries["bios_boot"]),
        "reloader_sha256": digest(reloader),
        "reloader_reference_count": len(references),
        "ccp_external_reference_count": ccp["external_reference_count"],
        "ccp_sha256": ccp["sha256"],
    }
    (rom / "rom-boot.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="ascii")
    print(f"ROM boot integration: {len(stub)}-byte entry at {origin:04X}h; "
          f"{len(references)} reloader and "
          f"{ccp['external_reference_count']} CCP references; "
          f"{manifest['spare_bytes']} bytes spare")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--z80pack-build", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--assembler", type=Path,
                        default=Path.home() / "bin/z80asm")
    parser.add_argument("--raw-tracks", type=int, required=True)
    parser.add_argument("--raw-slots", type=int, required=True)
    args = parser.parse_args()
    build(args.z80pack_build.resolve(), args.rom.resolve(),
          args.assembler.expanduser().resolve(), args.raw_tracks, args.raw_slots)


if __name__ == "__main__":
    main()
