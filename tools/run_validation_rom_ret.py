#!/usr/bin/env python3
"""Verify the protected CCP CALL/RET path and compare both warm exits on cpmsim."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import run_validation_rom_media as media
from run_validation_rom_media import character, exits, lookup, retry, returning, sha, tables

RECORD = media.RECORD.with_name("rom-media.json")
ENTRY = {"0027": "ENTRYTST/0027,TINY,XRET", "0509": "XRET,XZERO,XJUMP"}
CCP = {"0503": "CCPTEST/0028,XRET,CCPTEST/0002"}


def layout(image, listing):
    fields = lookup.layout(image, listing)
    rom = image / "rom"
    links = json.loads((rom / "rom-ccp.json").read_text())["links"]
    refs = json.loads((rom / "rom-references.json").read_text())["references"]
    manifest, _ = returning.verified_boot(image)
    if "CCP_RETURN" not in fields or sha(rom / "rom-ccp.rlm") != manifest["ccp_sha256"]:
        raise ValueError("expected the direct CCP return image")
    g = json.loads((image / "boot-format.json").read_text())
    geometry = tables.select_fdf(Path(g["fdf"]), g["format"])
    fields.update(exits.ccp.boot.layout(image), LIVE_PATH=links["LY_LERR"] + 1, BLOCK_BYTES=geometry.block_bytes)
    for symbol, key in (("UBS_LOGIN", "LOGIN"), ("UB_RDONLY", "READONLY")):
        fields[key], = {r["new_target"] for r in refs if f"({symbol})" in r["source"]}
    fields["WARM_BODY"], = [r["new_target"] for r in refs if r["packed_operand"] == fields["WARM_VECTOR"] + 1]
    reload_refs = json.loads((rom / "rom-reloader.json").read_text())["references"]
    fields["SYSTEM_WARM"], = [r["new_target"] for r in reload_refs if "C,SYS_WBOOT" in r["source"]]
    return fields


def reproduce(suite, prior, history):
    previous = json.loads(media.RECORD.read_text())
    if prior["baseline_sha256"] != sha(media.RECORD):
        raise ValueError("wrong media predecessor")
    history.mkdir()
    media.reproduce(suite, previous, history / "previous")
    for key in ("default", "combined"):
        check = media.extend(history, previous["default"] if key == "default" else previous, key)
        expected = prior["default"] if key == "default" else prior
        if any(check[k] != expected[k] for k in check):
            raise ValueError(f"incorrect {key} media ledger")


def extend(output, prior, key):
    sub = "default" if key == "default" else ""
    middle = output / ("entry-" + key)
    first = character.extend(output / "previous" / sub / "cards.tsv", prior, middle, ENTRY,
                             owner="ENTRYTST.COM", previous="-")
    return character.extend(middle / "cards.tsv", first, output / sub, CCP, owner="CCPTEST.COM", previous="-")


def qualify(images, simulator, suite, listing, output, *, monitor=None):
    prior = json.loads(RECORD.read_text())
    programs = {path: returning.pinned(suite, path) for path in (lookup.TEST, exits.ENTRY)}
    if (prior["suite_revision"] != returning.SUITE or sha(simulator) != prior["simulator_sha256"]
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]
            or set(images) != set(prior["runs"]) or set(exits.WITHHELD) != ENTRY.keys() | CCP.keys()):
        raise ValueError("unexpected campaign inputs")
    output.mkdir(parents=True)
    reproduce(suite, prior, output / "previous")
    fields = layout(images["332-focused"], listing)
    if any(layout(image, listing) != fields for image in images.values()):
        raise ValueError("inconsistent CCP layout")
    traced = lookup.observer(simulator, output, fields, source=exits.HEADER, callback="observe_exit")

    if monitor is not None:
        # A D506h paired build moves both private stack watches by five bytes.
        simulator = monitor
    history = json.loads((tables.BASE / "rom-returning.json").read_text())["runs"]

    def exercise(label):
        image = images[label]
        base = retry.inputs(image, simulator)
        groups = output / label / "groups"
        returning.qualify(image, suite, simulator, groups)
        cards = sha(groups / "cards.tsv")
        if cards != history[label]["cards_sha256"]:
            raise AssertionError(f"returning group results changed on {label}")
        result = exits.run(image, simulator, traced, output / label, base, fields,
                           (suite / lookup.TEST).read_bytes(), (suite / exits.ENTRY).read_bytes())
        if (result["program_sha256"] != programs[lookup.TEST] or sha(suite / exits.ENTRY) != programs[exits.ENTRY]
                or retry.inputs(image, simulator) != base):
            raise AssertionError(f"inputs changed on {label}")
        result.update(returning_cards_sha256=cards, returning_sha256=sha(groups / "returning.json"),
                      xret_sha256=sha(output / label / "stock/XRET.COM"))
        print(label, "protected, observed and paired RAM passed", result["stack_free"], flush=True)
        return label, result

    with ThreadPoolExecutor(max_workers=3) as pool:
        runs = dict(pool.map(exercise, images))
    default = extend(output, prior["default"], "default")
    combined = extend(output, prior, "combined")
    report = dict(scope="Cumulative Standard cpmsim evidence. Only 0493 and 0494 use PATH $$ in the combined count.",
                  baseline_sha256=sha(RECORD), default=default, **combined, controlled={**ENTRY, **CCP},
                  withheld={k: v for k, v in prior["withheld"].items() if k not in exits.WITHHELD},
                  suite_revision=returning.SUITE, programs=programs, suite_ledger_sha256=prior["suite_ledger_sha256"],
                  simulator_sha256=sha(simulator), observer_sha256=sha(traced), observer_header_sha256=sha(exits.HEADER),
                  ccp_listing_sha256=sha(listing), runner_sha256=sha(Path(__file__)), fixture_sha256=sha(exits.FIXTURE),
                  helpers={m.__name__: sha(Path(m.__file__)) for m in
                           (character, exits, lookup, media, retry, returning, tables)},
                  layout=fields, runs=runs)
    (output / "rom-ret.json").write_text(json.dumps(report, indent=2) + "\n")
    print(default["required"], combined["required"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "ccp-listing", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()}, args.simulator.resolve(), args.suite.resolve(),
            args.ccp_listing.resolve(), args.output.resolve())
