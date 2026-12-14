#!/usr/bin/env python3
"""Relocate file-backed RSX transaction overlays for the z80pack ROM map."""
from __future__ import annotations

import argparse
import binascii
import re
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from build_rom_reference_inventory import (
    DELTAS, live_target_ranges, relocation_offsets, resolve_target, shift_layout,
)
from build_ccp import assemble
from rsx_container import NAMES
from system_layout import LAYOUT

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build/system"
CFG_FILES = {
    "R3PLAN.RSX", "R3SLOTS.RSX", "R3SNAP.RSX", "R3CARR.RSX",
    "R3META.RSX", "R3MOVE.RSX",
}
RSX_FILES = {
    "R3COORD.RSX", "R3PROF.RSX", "R3KCTX.RSX", "R3KEEP.RSX",
    "R3KPRE.RSX", "R3FINAL.RSX", "R3DROP.RSX", "R3COMIT.RSX",
    "R3RESOL.RSX",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def artifact_paths(root: Path) -> dict[str, Path]:
    build = root / "build/system"
    result = {
        "RSXLOAD.BIN": build / "rsxloader.bin",
        "RSXRESOL.BIN": build / "rsxresolver.bin",
    }
    for name in sorted(CFG_FILES | RSX_FILES | {"R3CACHE.RSX"}):
        result[name] = build / name
    return result


def selector_source(root: Path) -> str:
    text = (root / "src/platform/z80pack/rsxsel.mac").read_text(encoding="ascii")
    layout = (root / "src/system/layout.inc").read_text(encoding="ascii").rstrip()
    if text.count("RS_DYNAMIC      EQU     0") != 1:
        raise ValueError("missing or duplicate RSX selector mode")
    text = text.replace("        INCLUDE layout.inc", layout)
    return text.replace("RS_DYNAMIC      EQU     0", "RS_DYNAMIC      EQU     1").replace(
        "        CSEG\n        .PHASE  ", "        ASEG\n        ORG     ").replace(
        "        .DEPHASE\n", "")


def cache_directory(root):
    listing = (root / "build/system/r3cache.lst").read_text(encoding="latin-1")
    address, = re.findall(r"^([0-9a-fA-F]{4}) .*?\bRB_DIR:", listing, re.M)
    return 512 + int(address, 16) - 0x1000


def cache_words(images, directory):
    # The worker directory contains a bitmap offset and a CRC per helper.
    return {directory + i*4 + 2: binascii.crc_hqx(images[name+".RSX"], 0xffff)
            for i, name in enumerate(NAMES)}


def normalize_cache(images, directory):
    data = bytearray(images["R3CACHE.RSX"])
    for offset, crc in cache_words(images, directory).items():
        if data[offset:offset+2] != crc.to_bytes(2, "little"):
            raise ValueError("cache CRC does not match assembled helper")
        data[offset:offset+2] = bytes(2)
    return bytes(data)


def alternate_build(delta: int, assembler: Path) -> dict[str, bytes]:
    with tempfile.TemporaryDirectory(
            prefix=f"bettercpm-rom-rsx-{delta:03x}-") as temporary:
        clone = Path(temporary) / "BetterCPM"
        shutil.copytree(
            ROOT, clone,
            ignore=shutil.ignore_patterns(".git", "build", "__pycache__", "*.pyc"))
        shift_layout(clone / "src/system/layout.inc", delta)
        for script in ("build_bdos.py", "build_rsxloader.py", "build_rsxresolver.py",
                       "build_rsx_runtime_overlays.py"):
            result = subprocess.run(
                [sys.executable, str(clone / "tools" / script)], cwd=clone,
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if result.returncode:
                tail = "\n".join(result.stdout.splitlines()[-30:])
                raise RuntimeError(
                    f"shifted RSX-overlay build +{delta:04X}h failed:\n{tail}")
        result = {name: path.read_bytes()
                  for name, path in artifact_paths(clone).items()}
        result["R3CACHE.RSX"] = normalize_cache(result, cache_directory(clone))
        selector = clone / "alternate/rsxselect.bin"
        selector.parent.mkdir()
        base = LAYOUT["RSX_SELECTOR"] + delta
        result["RSXSEL.BIN"] = assemble(
            assembler, selector_source(clone), selector,
            selector.with_suffix(".lst"), base)
        return result


def build(pack: Path, output: Path, selector: Path,
          assembler: Path = Path("/Users/nathanael/bin/z80asm")) -> dict[str, object]:
    manifest = json.loads((pack / "rom-pack.json").read_text(encoding="ascii"))
    placement = {
        row.split("\t")[0]: row.split("\t")
        for row in (ROOT / "metadata/rom-profile-ram-z80pack.tsv").read_text(
            encoding="ascii").splitlines()[1:]
    }
    cfg_base = int(placement["physical-sector-buffer"][3], 16)
    baseline = {name: path.read_bytes()
                for name, path in artifact_paths(ROOT).items()}
    output.mkdir(parents=True, exist_ok=True)
    baseline["RSXSEL.BIN"] = selector.read_bytes()
    if len(baseline["RSXSEL.BIN"]) > 1024-LAYOUT["RELOADER_CAPACITY"]:
        raise ValueError("ROM selector exceeds reloader tail")
    directory = cache_directory(ROOT)
    cache = baseline.pop("R3CACHE.RSX")
    baseline["R3CACHE.RSX"] = cache  # process last, after all fifteen slots
    shifted = [(alternate_build(delta, assembler), delta) for delta in DELTAS]
    live = live_target_ranges()
    output.mkdir(parents=True, exist_ok=True)
    reports: dict[str, object] = {}
    total = 0

    for name, source in baseline.items():
        if name == "RSXSEL.BIN":
            linked_base, runtime_base = (
                LAYOUT["RSX_SELECTOR"], cfg_base + LAYOUT["RELOADER_CAPACITY"])
        else:
            linked_base = LAYOUT["CONFIG"] if name in CFG_FILES else LAYOUT["RSX"]
            runtime_base = cfg_base if name in CFG_FILES else LAYOUT["RSX"]
            if name == "R3CACHE.RSX":
                linked_base = runtime_base = 0x1000  # staged worker remains relocatable
        alternates = [(images[name], delta) for images, delta in shifted]
        linked = normalize_cache(baseline, directory) if name == "R3CACHE.RSX" else source
        offsets = relocation_offsets(linked, alternates, name)
        image = bytearray(source)
        references = []
        occupied: set[int] = set()
        for offset in offsets:
            if occupied.intersection((offset, offset + 1)):
                raise ValueError(f"{name}: overlapping address word at {offset:04X}h")
            occupied.update((offset, offset + 1))
            old = int.from_bytes(source[offset:offset + 2], "little")
            if linked_base <= old < linked_base + len(source):
                kind, new, owners = (
                    "overlay-internal", runtime_base + old - linked_base, [name])
            elif old < LAYOUT["TPA"]:
                kind, new, owners = "transient-ram", old, ["TPA"]
            else:
                kind, new, owners = resolve_target(manifest, old, name, live)
            image[offset:offset + 2] = new.to_bytes(2, "little")
            references.append({
                "offset": offset, "old_target": old, "new_target": new,
                "target_class": kind, "target_owners": owners,
            })
        if name == "R3CACHE.RSX":
            slots = {n+".RSX": (output/(n+".RSX")).read_bytes() for n in NAMES}
            for offset, crc in cache_words(slots, directory).items():
                if occupied.intersection((offset, offset+1)):
                    raise ValueError("relocation overlaps helper CRC")
                image[offset:offset+2] = crc.to_bytes(2, "little")
        payload = bytes(image)
        (output / name).write_bytes(payload)
        reports[name] = {
            "linked_base": linked_base, "runtime_base": runtime_base,
            "bytes": len(payload), "sha256": digest(payload),
            "source_sha256": digest(source), "reference_count": len(references),
            "changed_words": sum(
                item["old_target"] != item["new_target"] for item in references),
            "references": references,
        }
        total += len(references)

    from rsx_container import PACK_NAME, pack as combine_slots
    (output / PACK_NAME).write_bytes(combine_slots({name:(output/name).read_bytes() for name in CFG_FILES | RSX_FILES | {"R3CACHE.RSX"}}))
    result: dict[str, object] = {
        "files": reports, "file_count": len(reports),
        "reference_count": total, "unresolved_targets": 0,
    }
    (output / "rom-rsx-overlays.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="ascii")
    print(f"ROM RSX overlays: {len(reports)} files, {total} address words resolved")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pack", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--selector", type=Path, required=True)
    parser.add_argument("--assembler", type=Path,
                        default=Path("/Users/nathanael/bin/z80asm"))
    args = parser.parse_args()
    build(args.pack.resolve(), args.output.resolve(), args.selector.resolve(),
          args.assembler.expanduser().resolve())


if __name__ == "__main__":
    main()
