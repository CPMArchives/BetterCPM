#!/usr/bin/env python3
"""Verify the executable but not yet boot-integrated z80pack ROM image."""
from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path

from system_layout import CURRENT_ONLY, PAIRED_XSUB

from build_rom_relocated_image import build

EXPECTED_COMPONENTS = {
    "bdos": 491 + CURRENT_ONLY,
    "bios": 122,
    "disk": 80,
    "extensions": 58,
    "fileloader": 13,
    "gateway": 23,
}
# Z_TRANSFER keeps its command in C, removing two ZP_COMMAND loads.
# The current-only line editor saves the live starting column for redisplay.
EXPECTED_CLASSES = {"immutable-rom": 466, "live-ram": 321 + CURRENT_ONLY}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pack", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--image", type=Path, required=True)
    args = parser.parse_args()
    pack = args.pack.resolve()
    inventory_path = args.inventory.resolve()
    image_dir = args.image.resolve()

    with tempfile.TemporaryDirectory(prefix="bettercpm-rom-relocated-") as temporary:
        regenerated = Path(temporary)
        expected = build(pack, inventory_path, regenerated)
        expected_image = (regenerated / "rom-image.bin").read_bytes()
    manifest = json.loads(
        (image_dir / "rom-image.json").read_text(encoding="ascii"))
    image = (image_dir / "rom-image.bin").read_bytes()
    source = (pack / "rom-pack.bin").read_bytes()
    inventory = json.loads(inventory_path.read_text(encoding="ascii"))
    if manifest != expected or image != expected_image:
        raise AssertionError("relocated ROM differs from independent regeneration")
    if len(image) != 0x2100 or digest(image) != manifest["sha256"]:
        raise AssertionError("relocated ROM size or hash is incorrect")
    if manifest["source_pack_sha256"] != digest(source):
        raise AssertionError("relocated ROM identifies the wrong packing source")
    if manifest["executable"] is not True:
        raise AssertionError("fully relocated image is not marked executable")
    if (manifest["boot_integrated"] is not False or
            manifest["protected_xip_qualified"] is not False):
        raise AssertionError("relocation artifact overclaims later qualification")
    if (manifest["relocation_words"] != 787 + CURRENT_ONLY or
            manifest["changed_words"] != 775 + CURRENT_ONLY or
            manifest["unchanged_final_words"] != 12 or
            manifest["changed_bytes"] != (1550 + 2 * CURRENT_ONLY if PAIRED_XSUB else 1551)):
        raise AssertionError("accepted relocation totals changed")
    if (manifest["accounted_layout_words"] != 806 + CURRENT_ONLY or
            manifest["mutable_template_fixups"] != 16 or
            manifest["mutable_already_final_words"] != 3):
        raise AssertionError("mutable layout-word accounting changed")
    if manifest["component_counts"] != EXPECTED_COMPONENTS:
        raise AssertionError("component relocation totals changed")
    if manifest["target_class_counts"] != EXPECTED_CLASSES:
        raise AssertionError("target-class relocation totals changed")
    bias = 5 if PAIRED_XSUB else 0
    if manifest["entries"] != {
            "system_init": 0xDF00,
            "system_boot": 0xDF20,
            "bios_boot": 0xf1a9 - bias,
            "bdos": 0xDF9E,
            "ram_template": 0xF476 - bias,
            "cold_initializer": 0xFDF2 - bias}:
        raise AssertionError("accepted executable entry inputs changed")

    base = manifest["base"]
    # Verify the instruction streams independently of the generated pack map.
    trampolines = (
        (0xECFB, "C3 06 FE"), (0xED01, "CD 0D FE"), (0xED39, "CD 13 FE"),
        (0xFE06, "ED 7B 41 D7 C3 FE EC"),
        (0xFE0D, "E5 2A 3D D7 E3 C9"), (0xFE13, "E5 2A 3F D7 E3 C9"),
    ) if PAIRED_XSUB else (
        (0xED00, "C3 0B FE"), (0xED06, "CD 12 FE"), (0xED3E, "CD 18 FE"),
        (0xFE0B, "ED 7B 3C D7 C3 03 ED"),
        (0xFE12, "E5 2A 38 D7 E3 C9"), (0xFE18, "E5 2A 3A D7 E3 C9"),
    )
    for address, expected in trampolines:
        code = bytes.fromhex(expected)
        if image[address-base:address-base+len(code)] != code:
            raise AssertionError(f"incorrect RSX trampoline or caller at {address:04X}h")
    operand_bytes: set[int] = set()
    components: Counter[str] = Counter()
    classes: Counter[str] = Counter()
    for reference in inventory["references"]:
        offset = reference["packed_operand"] - base
        positions = {offset, offset + 1}
        if operand_bytes & positions:
            raise AssertionError("relocation operands overlap")
        operand_bytes |= positions
        if int.from_bytes(source[offset:offset + 2], "little") != reference["old_target"]:
            raise AssertionError("packing source no longer contains recorded old target")
        if int.from_bytes(image[offset:offset + 2], "little") != reference["new_target"]:
            raise AssertionError("relocated image does not contain recorded new target")
        components[reference["component"]] += 1
        classes[reference["target_class"]] += 1
    if dict(sorted(components.items())) != EXPECTED_COMPONENTS:
        raise AssertionError("relocation records do not match component totals")
    if dict(sorted(classes.items())) != EXPECTED_CLASSES:
        raise AssertionError("relocation records do not match target-class totals")
    pack_map = json.loads((pack / "rom-pack.json").read_text())
    stack, = [s for s in pack_map["rsx_trampolines"] if s["owner"] == "rsx-stack-target"]
    op = stack["packed_operand"] - base - 1
    if op in operand_bytes or source[op] != 0x31 or image[op] != 0xc3:
        raise AssertionError("expected exactly one LD SP to JP conversion")
    operand_bytes.add(op)
    for offset, (old, new) in enumerate(zip(source, image)):
        if offset not in operand_bytes and old != new:
            raise AssertionError(f"non-operand byte changed at {base + offset:04X}h")

    reversed_image = bytearray(image)
    reversed_image[op] = 0x31
    for reference in inventory["references"]:
        offset = reference["packed_operand"] - base
        reversed_image[offset:offset + 2] = int(reference["old_target"]).to_bytes(2, "little")
    if bytes(reversed_image) != source:
        raise AssertionError("inverse relocation does not reproduce packed source")
    print(f"Relocated ROM verified: all {manifest['accounted_layout_words']} layout words accounted; "
          f"{manifest['relocation_words']} disjoint ROM words, "
          f"{manifest['changed_words']} changed values, {manifest['changed_bytes']} changed bytes, "
          "and one stack opcode conversion")


if __name__ == "__main__":
    main()
