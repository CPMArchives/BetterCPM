#!/usr/bin/env python3
"""Build and exercise the experimental D506h paired cpmsim profile in a private export."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/conformance/rom-xsub"
BASE = "c06869c3ce4f055e4f984d59c43d571f411d56e4"
LARGE = "Dictaphone 6000 CP/M Rev. A (80T, DS, DD, 692K)"


def experiment(output, simulator, suite, *, recovery=False, alignment=False, restore=False):
    alignment = alignment or restore
    output.mkdir(parents=True)
    source = output / "source"
    source.mkdir()
    # Pin the original test oracles and source together. Never patch a checkout.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTHONPATH", "BCPM_"))}
    env["GIT_CEILING_DIRECTORIES"] = str(output)
    with tempfile.TemporaryFile() as archive:
        subprocess.run(["git", "archive", BASE], cwd=ROOT, stdout=archive, env=env, check=True)
        archive.seek(0)
        subprocess.run(["tar", "-xf", "-"], cwd=source, stdin=archive, env=env, check=True)

    def apply(name):
        subprocess.run(["git", "apply", "--no-index", str(FIXTURES / (name + ".patch"))],
                       cwd=source, env=env, check=True)

    def run(label, *args):
        log = output / (label + ".log")
        with log.open("wb") as stream:
            result = subprocess.run([sys.executable, "-Bu", *args], cwd=source, env=env,
                                    stdout=stream, stderr=subprocess.STDOUT)
        if result.returncode:
            raise RuntimeError(f"{log}\n{log.read_text(errors='replace')[-1400:]}")
        print(label, "PASS", flush=True)

    def image(label, extra):
        target = source / "build" / label
        run(label, "tools/build_z80pack_image.py", "--simulator", cpu, "--output", target, *extra)
        args = ["--image-dir", target, "--simulator", cpu]
        run(label + "-xip", "tools/test_z80pack_rom_xip.py", *args)
        run(label + "-identity", "tools/test_z80pack_rom_identity.py", *args)
        receipt = json.loads((target / "rom/rom-xip-qualification.json").read_text())
        edge = receipt["guest_capacity"]["cases"]["default-bare"]
        if not receipt["protected_xip_qualified"] or (edge["accepted"], edge["rejected"], edge["gateway"]) != (
                54272, 54400, 0xD506):
            raise AssertionError(f"wrong boundary for {label}")

    apply("layout")
    env["PYTHONPATH"] = str(source / "tools")
    cpu = output / "monitor/cpmsim/cpmsim"
    run("monitor", "-c", """from pathlib import Path
import sys
from run_validation_rom_transfers import observer
original, work = map(Path, sys.argv[1:])
binary = observer(original, work, 'static void noop(void) {}', 'noop')
(binary.parent / 'srctools').symlink_to(original.parent / 'srctools')
""", simulator, output / "monitor")
    run("system", "tools/build_complete_system.py")
    image("shift", ["--rom-qualification"])

    # Enabling capture and rebinding is conditional on the plain shifted build.
    apply("resident")
    if recovery or alignment:
        apply("recovery")
    if alignment:
        apply("alignment")
    if restore:
        apply("restore")
    run("command", "tools/build_ccp.py")
    run("search", "tools/build_search.py")
    run("ted", "tools/build_ted.py")
    for name in ("ted-development/TED.COM", "help/HELP.COM", "fdb/FDB.COM"):
        shutil.copyfile(source / "build" / name, source / "build/utilities" / Path(name).name)
    image("pair", ["--rom-qualification"])
    image("pair692", ["--rom-qualification", "--format", LARGE])
    image("full692", ["--format", LARGE])
    run("lifecycle", FIXTURES / "qualify.py", output, simulator, suite, BASE)
    if alignment:
        run("alignment", FIXTURES / "alignment.py", "--prototype", output, "--output", output / "checks",
            *(["--restore"] if restore else []))
        if restore:
            run("retry", FIXTURES / "load_retry.py", "--restore", "--prototype", output,
                "--output", output / "load-retry")
    elif recovery:
        run("recovery", FIXTURES / "recovery.py", "--prototype", output, "--output", output / "checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("output", "simulator", "suite"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--restore", action="store_true",
                      help="require failed first RSX loads to preserve the aligned gateway")
    mode.add_argument("--alignment", action="store_true",
                      help="include recovery and test the 64-byte alignment gap in xx46h layouts")
    mode.add_argument("--recovery", action="store_true",
                        help="derive the native gateway on warm boot and test mixed RSX ownership")
    args = parser.parse_args()
    experiment(args.output.resolve(), args.simulator.resolve(), args.suite.resolve(), recovery=args.recovery,
               alignment=args.alignment, restore=args.restore)
