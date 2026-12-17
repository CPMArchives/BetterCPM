#!/usr/bin/env python3
"""Build the Standard cpmsim DRI-compatible ROM/RAM pairs in a separate target tree."""
from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from build_profiles import EQUATE, symbols

ROOT = Path(__file__).resolve().parents[1]
LARGE = "Dictaphone 6000 CP/M Rev. A (80T, DS, DD, 692K)"
PAIRS = {"332-focused": "pair", "692-focused": "pair692", "692-development": "full692"}
BIAS = 5
SHIFT = {"LY_SYS", "LY_BDOS", "LY_RSX", "LY_HIST", "LY_TPA"}


def move(word):
    return f"{int(word, 16) + BIAS:04X}"


def relocate_metadata(root):
    # Only the source objects below the end of the private BDOS stack
    # participate in the bias. The packed RAM template moves as one unit.
    for name in ("rom-ram-ownership", "rom-profile-ram-z80pack"):
        path = root / f"metadata/{name}.tsv"
        with path.open() as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        for row in rows:
            if "current_start" in row:
                if 0xD501 <= int(row["current_start"], 16) < 0xE42A:
                    for field in ("current_start", "current_end"):
                        row[field] = move(row[field])
            else:
                for field in ("ram_start", "ram_end"):
                    row[field] = move(row[field])
                if row["template_start"] != "none" and int(row["template_start"], 16) < 0xE42A:
                    row["template_start"] = move(row["template_start"])
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


def stage(root, *, current_only=False):
    # All child assemblers, differential relocation builds and tests must
    # see one layout. Never edit the source checkout or reuse its build/.
    root.mkdir(parents=True)
    evidence = ROOT / "docs/engineering/evidence"
    records = [folder.relative_to(ROOT) for folder in evidence.glob("*-cpmsim-rom") if folder.is_dir()]
    for folder in ("src", "metadata", "tools", "tests", "third_party", "packaging", "specifications", *records):
        shutil.copytree(ROOT / folder, root / folder, ignore=shutil.ignore_patterns("__pycache__", "* 2.*"))
    path = root / "src/system/layout.inc"
    text = path.read_text(encoding="ascii")
    base = symbols(text)
    switch = "PL_XSUB         EQU     0"
    if text.count(switch) != 1 or base["LY_TPA"] != 0xD501 or not SHIFT <= base.keys():
        raise ValueError("expected the canonical Standard layout")
    local = "PL_LOCAL        EQU     0"
    if text.count(local) != 1:
        raise ValueError("expected Standard current DU plus A0 fallback")
    if current_only:
        text = text.replace(local, local[:-1]+"1")
    text = EQUATE.sub(lambda m: m[1]+m[2]+"0"+move(m[3])+"H" if m[1] in SHIFT else m[0], text)
    path.write_text(text.replace(switch, switch[:-1]+"1"), encoding="ascii")
    relocate_metadata(root)
    # The guest probes independently pin the writable addresses under test.
    for name, count in (("com-limit", 2), ("config-dph", 20), ("history-reset", 4), ("restart", 2)):
        path = root / f"tests/fixtures/conformance/rom-{name}.mac"
        text, n = re.subn(r"\b0(D[1-9][0-9A-F]{2})H\b", lambda m: "0"+move(m[1])+"H", path.read_text())
        if n != count:
            raise ValueError(f"review the {name} RAM addresses")
        path.write_text(text)


def build(output, simulator, suite=None, *, current_only=False):
    root = output / "source"
    stage(root, current_only=current_only)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTHONPATH", "BETTERCPM_", "BCPM_"))}
    env["PYTHONPATH"] = str(root / "tools")
    env["GIT_CEILING_DIRECTORIES"] = str(output)

    def run(label, *args):
        log = output / (label + ".log")
        with log.open("wb") as stream:
            status = subprocess.run([sys.executable, "-Bu", *args], cwd=root, env=env,
                                    stdout=stream, stderr=subprocess.STDOUT)
        if status.returncode:
            raise RuntimeError(f"{log}\n{log.read_text(errors='replace')[-1400:]}")
        print(label, "PASS", flush=True)

    # Use a separate guard with the two stack watches at the new addresses.
    run("monitor", "-c", """from pathlib import Path
import sys
from run_validation_rom_transfers import observer
original, work = map(Path, sys.argv[1:])
binary = observer(original, work, 'static void noop(void) {}', 'noop')
(binary.parent / 'srctools').symlink_to(original.parent / 'srctools')
""", simulator, output / "monitor")
    cpu = output / "monitor/cpmsim/cpmsim"
    for component in ("complete_system", "search", "ted"):
        run(component, f"tools/build_{component}.py")
    for name in ("ted-development/TED.COM", "help/HELP.COM", "fdb/FDB.COM"):
        shutil.copyfile(root / "build" / name, root / "build/utilities" / Path(name).name)
    for label, name in PAIRS.items():
        target = root / "build" / name
        options = ["--rom-qualification"] if label.endswith("focused") else []
        if label.startswith("692"):
            options += ["--format", LARGE]
        run(name, "tools/build_z80pack_image.py", "--simulator", cpu, "--output", target, *options)
        for test in ("xip", "identity"):
            run(name+"-"+test, f"tools/test_z80pack_rom_{test}.py", "--image-dir", target, "--simulator", cpu)
    if suite is not None:
        run("qualification", "tools/run_validation_rom_xsub.py", "--simulator", simulator,
            "--suite", suite, "--output", output / "results")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current-only", action="store_true",
                        help="use current drive/user only at boot and PATH /DEFAULT, plus DRI console behavior")
    parser.add_argument("--suite", type=Path, help="also qualify XSUB and rebuild the cumulative ledgers")
    for option in ("output", "simulator"):
        parser.add_argument("--"+option, type=Path, required=True)
    args = parser.parse_args()
    build(args.output.resolve(), args.simulator.resolve(), args.suite.resolve() if args.suite else None,
          current_only=args.current_only)
