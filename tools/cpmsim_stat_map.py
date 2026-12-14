"""Generate STAT's fixed upper rows from this cpmsim ROM link and RAM placement."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from system_layout import LAYOUT

ROOT = Path(__file__).resolve().parents[1]
# Each group ends at the exclusive end of the last named placement. The live
# descriptor and PDS code handle everything below LY_SYS, even on a ROM boot.
RAM_GROUPS = (
    ("gateway-entry-reserve", "Gateway entry reserve"),
    ("system-stack", "System stack"),
    ("gateway-handoff-reserve", "Gateway handoff reserve"),
    ("cpx-profile", "ECB and CPX profile"),
    ("numeric-path", "Monitor, COM result and PATH"),
    ("gateway-tail-reserve", "Gateway tail reserve"),
    ("bdos-stack", "BDOS state and private stack"),
    ("rsx-stack-target", "Extension state and RSX targets"),
    ("disk-session-state", "Drive profiles and disk state"),
    ("bios-disk-state", "BIOS disk state"),
    ("file-stream-fcb", "File service FCB"),
    ("live-disk-tables", "Drive tables and disk workspace"),
    ("rsx-profile", "Active RSX reconstruction table"),
    ("directory-buffer", "Directory transfer buffer"),
    ("module-config-buffer", "Shared physical/module buffers"),
)
ROM_LABELS = {
    "gateway": "ROM system gateway", "bdos": "ROM BDOS",
    "extensions": "ROM extension services", "disk": "ROM disk services",
    "bios": "ROM BIOS", "fileloader": "ROM file services",
    "ram-template": "ROM RAM initialization template",
    "cold-initializer": "ROM cold initializer", "rsx-trampolines": "ROM RSX trampolines",
}


def fixed_rows(rom: Path):
    """Return ascending, half-open ranges. Reject an incomplete or stale link."""
    pack = json.loads((rom / "rom-pack.json").read_text())
    boot = json.loads((rom / "rom-boot.json").read_text())
    template = json.loads((rom / "ram-init.json").read_text())
    rows = []

    def add(low, end, label):
        expected = rows[-1][1] if rows else LAYOUT["SYSTEM"]
        if low != expected or not low < end <= 0x10000:
            raise ValueError(f"invalid STAT range for {label}: {low:04X}..{end:04X}, expected {expected:04X}")
        rows.append((low, end, label))

    with (ROOT / "metadata/rom-profile-ram-z80pack.tsv").open(encoding="ascii") as stream:
        placements = list(csv.DictReader(stream, delimiter="\t"))
    cursor = template["base"]
    groups = iter(RAM_GROUPS)
    group = next(groups)
    start = LAYOUT["SYSTEM"]
    for row in placements:
        if int(row["ram_start"], 16) != cursor:
            raise ValueError("noncontiguous STAT RAM placement")
        cursor = int(row["ram_end"], 16) + 1
        if group and row["entry"] == group[0]:
            add(start, cursor, group[1])
            start = cursor
            group = next(groups, None)
    if group or start != cursor or cursor != template["end"] or boot["base"] != pack["base"]:
        raise ValueError("inconsistent STAT RAM/ROM boundaries")
    if cursor < pack["base"]:
        add(cursor, pack["base"], "Unused RAM below ROM")
    for component in pack["components"]:
        fragments = component["fragments"]
        if not fragments:  # tables live entirely in RAM
            continue
        low = end = fragments[0]["rom_start"]
        for fragment in fragments:
            if fragment["rom_start"] != end:
                raise ValueError("noncontiguous ROM component")
            end = fragment["rom_end"]
        if component["name"] == "bios" and low != boot["bios_boot"]:
            raise ValueError("STAT BIOS does not match ROM entry")
        add(low, end, ROM_LABELS[component["name"]])
    for segment in pack["segments"]:
        add(segment["rom_start"], segment["rom_end"], ROM_LABELS[segment["name"]])
    end = boot["entry"] + boot["stub_bytes"]
    add(boot["entry"], end, "ROM boot entry")
    if end + boot["spare_bytes"] != 0x10000:
        raise ValueError("inconsistent ROM spare count")
    if end < 0x10000:
        add(end, 0x10000, "Unused ROM")
    return boot["bios_boot"] + 3, rows


def assembly(rom: Path) -> str:
    wboot, rows = fixed_rows(rom)
    table = [f"SM_WBOOT EQU 0{wboot:04X}H", f"SM_COUNT EQU {len(rows)}", "SM_ROWS:"]
    strings = []
    for i, (low, _, label) in enumerate(reversed(rows)):
        table.append(f"        DW 0{low:04X}H,SM_T{i}")
        strings.append(f"SM_T{i}: DB '{label}$'")
    return "\n".join(table + strings)
