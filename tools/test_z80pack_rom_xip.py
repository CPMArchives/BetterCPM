#!/usr/bin/env python3
"""Qualify the integrated BetterCP/M ROM under the locked cpmsim guard."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from system_layout import PAIRED_XSUB

from test_cpmsim_stat_maps import qualify as qualify_stat_maps
from test_z80pack_rom_boot import qualify as qualify_boot, verified_boot
from test_z80pack_rom_capacity import qualify as qualify_capacity
from test_z80pack_rom_config import qualify as qualify_config
from test_z80pack_rom_storage import qualify as qualify_storage
from test_cpmsim_rom_guard import (
    ROM_START, build_guarded_simulator, prove_guard_primitives,
)

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image-dir", type=Path,
                        default=ROOT / "build/z80pack")
    parser.add_argument("--z80pack-source", type=Path,
                        default=Path.home() / "projects/git/z80pack")
    parser.add_argument("--simulator", type=Path, help="use an already reconstructed qualification emulator")
    args = parser.parse_args()
    image = args.image_dir.resolve()
    source = args.z80pack_source.expanduser().resolve()
    receipt = image / "rom/rom-xip-qualification.json"
    # A failed rerun must never leave an earlier PASS for the current inputs.
    receipt.unlink(missing_ok=True)
    manifest, boot_hex = verified_boot(image)
    overlays_path = image / "rom/rsx-overlays/rom-rsx-overlays.json"
    overlays = json.loads(overlays_path.read_text(encoding="ascii"))
    if (overlays["file_count"] != 19 or overlays["reference_count"] != (866 if PAIRED_XSUB else 863) or
            overlays["unresolved_targets"] != 0):
        raise AssertionError("ROM RSX-overlay relocation inventory changed")
    for name, entry in overlays["files"].items():
        artifact = (image / "rom/rsx-overlays" / name).read_bytes()
        if hashlib.sha256(artifact).hexdigest() != entry["sha256"]:
            raise AssertionError(f"{name}: relocated artifact hash mismatch")
    selector_gateway = [
        row for row in overlays["files"]["RSXSEL.BIN"]["references"]
        if row["old_target"] == 0xF07D
    ]
    if (len(selector_gateway) != 1 or
            selector_gateway[0]["new_target"] != (0xDAFF if PAIRED_XSUB else 0xDAFA) or
            selector_gateway[0]["target_class"] != "live-ram"):
        raise AssertionError("ROM RSX selector retained its conventional gateway")

    with tempfile.TemporaryDirectory(prefix="bettercpm-rom-xip-") as temporary:
        work = Path(temporary)
        simulator = args.simulator.resolve() if args.simulator else build_guarded_simulator(source, work)
        simulator_sha256 = hashlib.sha256(simulator.read_bytes()).hexdigest()
        prove_guard_primitives(simulator, work)
        stack_report = image / "rom/rom-stack-qualification.json"
        qualify_boot(image, simulator, boot_hex, ROM_START, stack_report)
        stat_maps = qualify_stat_maps(image, simulator, boot_hex)
        storage_dir = work / "storage"
        storage_dir.mkdir()
        storage = qualify_storage(image, simulator, boot_hex, storage_dir)
        if storage["unchanged_sha256"]["drivea.dsk"] != stat_maps["rom"]["disk_sha256"]:
            raise AssertionError("storage and STAT checks used different ROM disks")
        config_dir = work / "config"
        config_dir.mkdir()
        config = qualify_config(image, simulator, boot_hex, config_dir)
        if config["input_sha256"] != stat_maps["rom"]["disk_sha256"]:
            raise AssertionError("CONFIG and STAT checks used different ROM disks")
        capacity_dir = work / "capacity"
        capacity_dir.mkdir()
        capacity = qualify_capacity(image, simulator, boot_hex, capacity_dir)
        if capacity["input_sha256"] != stat_maps["rom"]["disk_sha256"]:
            raise AssertionError("capacity and STAT checks used different ROM disks")
        workspace_report = image / "rom/rom-workspace-lifetimes.json"
        subprocess.run([
            sys.executable, str(ROOT / "tools/test_rom_workspace_lifetimes.py"),
            "--image-dir", str(image), "--report", str(workspace_report),
        ], cwd=ROOT, check=True)
        if hashlib.sha256(simulator.read_bytes()).hexdigest() != simulator_sha256:
            raise AssertionError("cpmsim changed during ROM qualification")
    measurements = json.loads(stack_report.read_text(encoding="ascii"))
    workspace = json.loads(workspace_report.read_text(encoding="ascii"))

    report = {
        "boundary": int(ROM_START, 16),
        "image_sha256": manifest["sha256"],
        "hex_sha256": hashlib.sha256(boot_hex).hexdigest(),
        "entry": manifest["entry"],
        "simulator_sha256": simulator_sha256,
        "boot_integrated": True,
        "system_disk_sha256": hashlib.sha256(
            (image / "rom-disks/drivea.dsk").read_bytes()).hexdigest(),
        "function_182_before_and_after_warm_boot": True,
        "protected_xip_qualified": True,
        "cpu_write_rejected": True,
        "dma_write_rejected": True,
        "control_change_rejected": True,
        "cpx_load_list_reconstruct_unload_qualified": True,
        "rsx_load_list_unload_qualified": True,
        "rsx_overlay_file_count": overlays["file_count"],
        "rsx_overlay_reference_count": overlays["reference_count"],
        "rsx_overlay_manifest_sha256": hashlib.sha256(
            overlays_path.read_bytes()).hexdigest(),
        "stacks": measurements["stacks"],
        "pds_profiles": measurements["profiles"],
        "stat_maps": stat_maps,
        "guest_storage": storage,
        "guest_config": config,
        "guest_capacity": capacity,
        "workspace": workspace,
    }
    if verified_boot(image) != (manifest, boot_hex):
        raise AssertionError("ROM boot inputs changed during qualification")
    with tempfile.TemporaryDirectory(dir=receipt.parent) as staging:
        pending = Path(staging) / receipt.name
        pending.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="ascii")
        pending.replace(receipt)
    print("PASS: BetterCP/M executes in place at DF00h with locked CPU and DMA "
          "write protection")


if __name__ == "__main__":
    main()
