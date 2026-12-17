#!/usr/bin/env python3
"""Qualify unmodified DRI XSUB on the paired Standard D506h build."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

from build_cpmsim_compat import PAIRS, ROOT
import run_validation_rom_ret as ret
import run_validation_rom_path as search
from run_validation_rom_ret import character, lookup, returning, retry, sha, tables
from system_layout import CURRENT_ONLY, PAIRED_XSUB

FIXTURES = ROOT / "tests/fixtures/conformance/rom-xsub"
sys.path.insert(0, str(FIXTURES))
import alignment
import matrix
import ownership
import qualify
import recovery
from matrix import submit

RECORD = ret.RECORD.with_name("rom-ret.json")
CARD = {"0621": "DRI SUBMIT,XSUB,IN42/BATCH42,FINAL,IN42/MANUAL"}


def configurations(image, monitor, traced, files, output):
    base = dict(retry.inputs(image, monitor), simulator_sha256=sha(traced))

    def check(profile):
        ids, lengths, old, maximum = profile
        label = "".join(map(str, ids))
        work = output / label
        gap = 64 if old & 255 == 0x46 else 0
        gate = old - gap
        temporary = bool(old & 0x80)
        row = dict(lengths=lengths, gap=gap, temporary=temporary)
        for name, size in (("bare", 0), ("test_rsx", alignment.TEST)):
            row[name] = matrix.boundary(image, monitor, work / name, ids, lengths, old, maximum, size, gap=gap)
        row.update(matrix.installation(image, traced, work / "dri", ids, gate, files, base,
                                       direct=True, temporary=temporary))
        row["transitions"] = alignment.transitions(image, monitor, traced, work / "mixed", ids, lengths,
                                                   gate, maximum, files, base, restore=True, direct=True,
                                                   gap=gap, temporary=temporary)
        print(label, f"{gate:04X}", row["outcome"], flush=True)
        return label, row

    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = dict(pool.map(check, matrix.profiles()))
    if (len(rows) != 32 or sum(bool(row["gap"]) for row in rows.values()) != 12
            or sum(row["temporary"] for row in rows.values()) != 16
            or sum(row["outcome"] == "BATCH42 and release" for row in rows.values()) != 32):
        raise AssertionError("unexpected XSUB configuration coverage")
    return rows


def extend(history, output, prior, key):
    source = history / key / "cards.tsv"
    target = "baseline-a0" if CURRENT_ONLY and key == "default" else key
    return character.extend(source, prior, output / target, CARD, owner="CCPTEST.COM", previous="-")


def run(original, suite, output):
    if not PAIRED_XSUB:
        raise ValueError("run the copy in the paired build's source/tools directory")
    prior = json.loads(RECORD.read_text())
    if (prior["withheld"] != {"0621": submit.BLOCKER} or prior["baseline_sha256"] != sha(ret.RECORD)
            or prior["suite_revision"] != returning.SUITE or prior["simulator_sha256"] != sha(original)):
        raise ValueError("unexpected Phase 2 baseline")
    output.mkdir(parents=True)
    monitor = ROOT.parent / "monitor/cpmsim/cpmsim"
    build = ROOT / "build"
    images = {label: build / name for label, name in PAIRS.items()}
    listing = build / "ccp/ccp.lst"
    history = output / "termination"
    ret.qualify(images, original, suite, listing, history, monitor=monitor)
    repeated = json.loads((history / "rom-ret.json").read_text())
    for item in ("default", "required", "cards_sha256", "controlled_phases", "programs", "suite_ledger_sha256"):
        if repeated[item] != prior[item]:
            raise AssertionError(f"Phase 2 changed at {item}")
    fields = repeated["layout"]
    if (fields["WARM_VECTOR"], fields["TPATOP"], fields["CCP_RETURN"]) != (0xF1A7, 0xD665, 0xDF1C):
        raise ValueError("unexpected paired gateway or continuation")
    files = submit.sources(suite, images["692-development"], output)
    traced = lookup.observer(original, output, dict(fields, DRI_PROFILE=1),
                             source=submit.HEADER, callback="observe_submit")

    # The combined count relies on 0493 and 0494 in current-only mode.
    # Exercise both search policies again with the matching pair of PATH utilities.
    path_checks = output / "lookup"
    path_checks.mkdir()
    path_fields = lookup.layout(images["332-focused"], listing)
    path_fields["LIVE_PATH"] = fields["LIVE_PATH"]
    if CURRENT_ONLY:
        path_fields["FULL_FCB"] = 1
    path_observer = lookup.observer(original, path_checks, path_fields)
    test = (suite / lookup.TEST).read_bytes()
    module = (build / "cpx/RCP.CPX").read_bytes()
    conventional = search.padded((build / "utilities/PATH.COM").read_bytes())

    def exercise(label):
        image = images[label]
        before = retry.inputs(image, monitor)
        protected = search.padded((image / "rom/PATH.COM").read_bytes())
        policy = search.run(image, monitor, path_observer, path_checks / label, before, test, module,
                            conventional, protected)
        if policy["program_sha256"] != prior["programs"][lookup.TEST] or protected == conventional:
            raise AssertionError("mismatched PATH controls")
        row = qualify.check(image, monitor, traced, files, output / label, direct=True)
        row["lookup"] = policy
        row["recovery"] = recovery.check(image, monitor, traced, files, output / label / "recovery", direct=True)
        if CURRENT_ONLY:
            geometry = (16, 64) if label == "332-focused" else (32, 320)
            row["media"] = {
                case: ret.media.run_case(image, monitor, before, output / label / "media" / case, case, geometry)
                for case in ret.media.CASES if case != "outside" or geometry[0] == 32
            }
        if retry.inputs(image, monitor) != before:
            raise AssertionError(f"media changed for {label}")
        return label, dict(qualify.metrics(image), **row)

    with ThreadPoolExecutor(max_workers=3) as pool:
        runs = dict(pool.map(exercise, images))
    profiles = configurations(images["332-focused"], monitor, traced, files, output / "profiles")
    default = extend(history, output, prior["default"], "default")
    combined = extend(history, output, prior, "")
    report = dict(scope="Cumulative Standard cpmsim D506h evidence with default PDS. Only 0493 and 0494 use PATH $$ in the combined count.",
                  baseline_sha256=sha(RECORD), default=default, **combined, controlled=CARD, withheld={},
                  suite_revision=returning.SUITE, suite_ledger_sha256=prior["suite_ledger_sha256"],
                  files={name: tables.digest(data) for name, data in files.items()},
                  original_sha256=sha(original), simulator_sha256=sha(monitor), observer_sha256=sha(traced),
                  path_observer_sha256=sha(path_observer), builder_sha256=sha(ROOT / "tools/build_cpmsim_compat.py"),
                  observer_header_sha256=sha(submit.HEADER), runner_sha256=sha(Path(__file__)),
                  helpers={m.__name__: sha(Path(m.__file__)) for m in
                           (submit, ret, search, matrix, alignment, ownership, recovery, qualify)},
                  layout=fields, termination=repeated["runs"], runs=runs, profiles=profiles)
    name = "rom-xsub.json"
    if CURRENT_ONLY:
        import rom_current_only
        rom_current_only.complete(suite, output, report, RECORD.with_name(name), images, original, monitor)
        name = "rom-current-only.json"
    (output / name).write_text(json.dumps(report, indent=2) + "\n")
    print(name, report["default"]["required"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    run(args.simulator.resolve(), args.suite.resolve(), args.output.resolve())
