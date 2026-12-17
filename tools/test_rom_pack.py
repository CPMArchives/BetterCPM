#!/usr/bin/env python3
"""Verify the complete but deliberately unrelocated z80pack ROM packing artifact."""
from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

from system_layout import PAIRED_XSUB

from build_rom_pack import ROM_BASE, ROM_END, build, component_inputs


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--z80pack-build", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--pack", type=Path, required=True)
    args = parser.parse_args()
    pack_dir = args.pack.resolve()
    with tempfile.TemporaryDirectory(prefix="bettercpm-rom-pack-") as temporary:
        regenerated = Path(temporary)
        expected = build(args.z80pack_build.resolve(), args.artifacts.resolve(), regenerated)
        expected_image = (regenerated / "rom-pack.bin").read_bytes()
    image = (pack_dir / "rom-pack.bin").read_bytes()
    manifest = json.loads((pack_dir / "rom-pack.json").read_text(encoding="ascii"))
    if manifest != expected:
        raise AssertionError("ROM packing manifest differs from regenerated facts")
    if image != expected_image:
        raise AssertionError("ROM packing image differs from independent regeneration")
    if len(image) != ROM_END - ROM_BASE or digest(image) != manifest["sha256"]:
        raise AssertionError("ROM packing image size or hash is incorrect")
    if manifest["executable"] is not False:
        raise AssertionError("unrelocated packing artifact claims to be executable")

    sources = {name: (base, path.read_bytes())
               for name, base, path in component_inputs(args.z80pack_build.resolve())}
    covered = 0
    for component in manifest["components"]:
        base, source = sources[component["name"]]
        if base != component["source_base"] or digest(source) != component["source_sha256"]:
            raise AssertionError(f"{component['name']} source identity changed")
        for fragment in component["fragments"]:
            old = fragment["source_start"] - base
            packed = fragment["rom_start"] - ROM_BASE
            count = fragment["bytes"]
            if image[packed:packed + count] != source[old:old + count]:
                raise AssertionError(f"{component['name']} fragment is not byte exact")
            covered += count
    slots = sum(c["link_operand_bytes"] for c in manifest["components"])
    if slots != 6 or covered != manifest["immutable_source_bytes"] + slots:
        raise AssertionError("immutable fragment coverage is incomplete")
    if sum(component["mutable_bytes"] for component in manifest["components"]) != 886:
        raise AssertionError("mutable complement is not the accepted 886 source bytes")

    mutable = {c["name"]: c["mutable_bytes"] for c in manifest["components"]}
    if mutable != {"gateway": 90, "bdos": 121, "extensions": 11, "disk": 38,
                   "bios": 14, "fileloader": 36, "tables": 576}:
        raise AssertionError(f"mutable ownership changed by component: {mutable}")

    for segment, filename in zip(manifest["segments"], ("ram-init.bin", "cold-init.bin")):
        data = (args.artifacts.resolve() / filename).read_bytes()
        start = segment["rom_start"] - ROM_BASE
        if image[start:start + len(data)] != data or digest(data) != segment["sha256"]:
            raise AssertionError(f"{segment['name']} segment is not byte exact")
    used = manifest["used_bytes"]
    if image[used:] != b"\xFF" * manifest["spare_bytes"]:
        raise AssertionError("ROM packing padding is not erased-state FFh")
    bias = 5 if PAIRED_XSUB else 0
    if manifest["used_bytes"] != 7966 - bias or manifest["spare_bytes"] != 482 + bias:
        raise AssertionError("accepted ROM packing budget changed")
    if manifest["candidate_entry_inputs"] != {
            "template": 0xF476 - bias, "cold_initializer": 0xFDF2 - bias, "bdos": 0xDF9E}:
        raise AssertionError("accepted candidate entry addresses changed")
    print(f"ROM packing verified: {5488 - bias} immutable-source + 2428 template + "
          f"25 initializer + 6 operand + 19 trampoline bytes; {482 + bias} spare; relocation still required")


if __name__ == "__main__":
    main()
