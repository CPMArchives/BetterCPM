#!/usr/bin/env python3
"""Check a successful XIP receipt and reject altered inputs before guest execution."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from system_layout import PAIRED_XSUB

TOOLS = Path(__file__).resolve().parent
RECEIPT = "rom-xip-qualification.json"


def changed_record(data: bytes, index: int, offset: int) -> bytes:
    """Change one byte while preserving the Intel HEX record checksum rule."""
    lines = data.splitlines(keepends=True)
    record = bytearray.fromhex(lines[index][1:].decode("ascii"))
    record[offset] ^= 1
    record[-1] = -sum(record[:-1]) & 0xff
    lines[index] = b":" + record.hex().upper().encode("ascii") + b"\n"
    return b"".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image-dir", type=Path, required=True)
    parser.add_argument("--simulator", type=Path, required=True)
    args = parser.parse_args()
    original = args.image_dir / "rom"
    manifest = (original / "rom-boot.json").read_bytes()
    payload = (original / "rom-boot.bin").read_bytes()
    boot_hex = (original / "rom-boot.hex").read_bytes()
    previous = (original / RECEIPT).read_bytes()
    report = json.loads(previous)
    if (report["protected_xip_qualified"] is not True or
            report["entry"] != (0xFE19 if PAIRED_XSUB else 0xFE1E) or report["entry"] != json.loads(manifest)["entry"] or
            report["image_sha256"] != hashlib.sha256(payload).hexdigest() or
            report["hex_sha256"] != hashlib.sha256(boot_hex).hexdigest() or
            report["simulator_sha256"] != hashlib.sha256(args.simulator.read_bytes()).hexdigest()):
        raise AssertionError("XIP receipt does not identify this boot image and simulator")

    # No disks, overlays or executable are supplied. Each failure must be
    # specifically attributable to boot verification before those are needed.
    with tempfile.TemporaryDirectory(prefix="bettercpm-rom-identity-") as temporary:
        image = Path(temporary)
        rom = image / "rom"
        rom.mkdir()
        (rom / "rom-boot.json").write_bytes(manifest)
        (rom / "rom-boot.bin").write_bytes(payload)
        cases = {
            "FFFFh padding": changed_record(boot_hex, -2, -2),
            "start address": changed_record(boot_hex, -1, 2),
            "missing start record": boot_hex[:boot_hex.rindex(b":")],
            "extra record": boot_hex + boot_hex.splitlines(keepends=True)[-1],
        }
        for name, altered in cases.items():
            (rom / "rom-boot.hex").write_bytes(altered)
            for tool in ("test_z80pack_rom_xip.py", "test_z80pack_rom_boot.py",
                         "test_cpmsim_stat_maps.py"):
                integrated = tool == "test_z80pack_rom_xip.py"
                if integrated:
                    (rom / RECEIPT).write_bytes(previous)
                run = subprocess.run(
                    [sys.executable, "-B", str(TOOLS / tool), "--image-dir", str(image),
                     "--simulator", str(image / "absent-simulator")],
                    capture_output=True, text=True, timeout=15)
                if (run.returncode == 0 or
                        "AssertionError: ROM boot HEX does not match" not in run.stderr):
                    raise AssertionError(f"{tool} failed to reject {name}: {run.stderr}")
                if integrated and (rom / RECEIPT).exists():
                    raise AssertionError(f"stale XIP success after {name}")
    print("PASS: boot and simulator identity, four HEX changes rejected by all three "
          "drivers, stale XIP receipts removed")


if __name__ == "__main__":
    main()
