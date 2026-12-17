"""Account for cpmsim current-only evidence separately from the Phase 3 control."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import run_validation_rom as returning
import run_validation_rom_character as character
import run_validation_rom_exit as exits
import run_validation_rom_iofields as io
import run_validation_rom_media as media
import run_validation_rom_path as search
from run_validation_returning import sha

MAPPING = "docs/profiles/profile-case-map.tsv"
REGISTRY = "docs/profiles/Compatibility Profile Registry 1.0-rc1.tsv"
ORACLES = "docs/conformance/tables/oracle-definitions.tsv"
# These are observations under the named profile contracts. In particular
# the two default FCB propositions share one observation at COM entry.
CHECKED = {
    "DRI-CCP-ECO": {"0012": "two_fcbs", "0506": "two_fcbs"},
    "DRI-CCP": {"0478": "line_limit"},
    "DECLARED-CCP": {"0508": "tail_limit"},
    "CCP-LIFECYCLE": {"0512": "exit_context"},
    "IOBYTE-DEVICE": {"0446": "physical_routes"},
    "BIOS-LIST": {"0472": "list_status"},
    "REMOVABLE-MEDIA": {"0389": "media_change"},
}


def audit(suite, ledger):
    inputs = {name: returning.pinned(suite, name) for name in (MAPPING, REGISTRY, ORACLES)}
    with (suite / MAPPING).open() as stream:
        rows = [r for r in csv.DictReader(stream, delimiter="\t") if r["classification"] == "PROFILE REQUIRED"]
    mapped = {r["ledger_entry"]: r["profile_id"] for r in rows}
    with ledger.open() as stream:
        current = {r["ledger_entry"]: r["selected_profile_ids"] for r in csv.DictReader(stream, delimiter="\t")
                   if r["classification"] == "PROFILE REQUIRED"}
    if len(rows) != 28 or len(mapped) != 28 or mapped != current:
        raise ValueError("profile registry and cumulative ledger disagree")
    for profile, cases in CHECKED.items():
        if {card for card, owner in mapped.items() if owner == profile} != cases.keys():
            raise ValueError(f"review {profile} coverage")
    pending = {}
    for card, owner in mapped.items():
        if owner not in CHECKED:
            pending.setdefault(owner, []).append(card)
    return dict(inputs=inputs, checked=CHECKED, unassessed=pending)


def complete(suite, output, report, baseline, images, original, monitor):
    previous = json.loads(baseline.read_text())
    if (report["default"] != previous["default"] or report["baseline_sha256"] != previous["baseline_sha256"]
            or any(report[k] != previous[k] for k in ("cards_sha256", "required", "suite_revision",
                                                      "controlled_phases", "suite_ledger_sha256"))):
        raise ValueError("failed to reconstruct Phase 3 ledgers")
    # The effective default was exercised before any valid PATH edit.
    # Only promote the two open lookup rows. Independently compare all
    # 627 rows against the previously combined result.
    ledger = output / "baseline-a0/cards.tsv"
    updates = {k: search.CARDS[k] for k in ("0493", "0494")}
    current = character.extend(ledger, report["default"], output / "default", updates,
                               owner="CCPTEST.COM", previous="-")
    if any(report[key] != value for key, value in current.items()):
        raise ValueError("current-only and combined evidence disagree")
    device_output = output / "devices"
    device_output.mkdir()
    devices = io.measure(images, original, monitor, device_output)
    for label, run in devices["runs"].items():
        if run["image_sha256"] != report["runs"][label]["lookup"]["image_sha256"]:
            raise ValueError("different ROMs for device and CCP tests")
    report.update(devices=devices, scope="Cumulative Standard D506h with current-only boot lookup and default PDS. "
                        "Profile observations are separate from the 430 baseline requirements.",
                  baseline_sha256=sha(baseline), default=current, a0_control=previous["default"]["required"],
                  controlled={**report["controlled"], **updates}, profile_audit=audit(suite, ledger),
                  lookup_header_sha256=sha(search.lookup.HEADER), marker_sha256=sha(search.ccp.MARKER),
                  media_source_sha256=sha(media.PROBE), accounting_sha256=sha(Path(__file__)))
    for module in (returning, character, exits, media, io, io.devices, io.transfers):
        report["helpers"][module.__name__] = sha(Path(module.__file__))
