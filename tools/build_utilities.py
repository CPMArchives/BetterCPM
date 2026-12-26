#!/usr/bin/env python3
"""Build the complete BetterCP/M command-utility collection.

This is the canonical entry point for programs which an operator invokes as
ordinary .COM files.  Individual builders remain useful during development;
keeping the collection here prevents boot-image builders and release notes
from acquiring different ideas of what constitutes the BetterCP/M tool set.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

# Ordered roughly as an operator meets the programs: system management,
# standard CP/M commands, information, then batch processing.  Some builders
# emit more than one command, and BUILD_BATCH also emits BATCHIO.RSX because
# XSUB cannot be built or tested sensibly without its protected companion.
BUILDERS = (
    "fdb",                  # FDB.COM and matching FDBVIEW.OVL
    "disk_utilities",       # CONFIG.COM, DUP.COM, SYSGEN.COM, SYSBUILD.COM
    "ndr",                  # NDR.COM and its portable NDR.RSX provider
    "help",                 # Topic reader and editable library
    "path",                 # Numeric command-search policy
    "cpx_utility",          # CPX.COM
    "rsx_utilities",        # RSX.COM and its diagnostic companions
    "rcp_transients",       # DIR.COM, USER.COM, CLS.COM, VER.COM, COPY.COM, MOVE.COM
    "era",
    "ren",
    "type",
    "pip",
    "dump",
    "noah",
    "compare",
    "crc",
    "md5sum",
    "patch",
    "ddt",
    "dasm",
    "dsym",
    "dlink",
    "warm",
    "stat",
    "time",
    "batch",                # SUBMIT.COM, XSUB.COM, BATCHIO.RSX
)


def main() -> None:
    for name in BUILDERS:
        command = [sys.executable, str(ROOT / "tools" / f"build_{name}.py")]
        if name != "fdb":
            command.extend(["--assembler", str(Path.home() / "bin/z80asm")])
        subprocess.run(command, cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
