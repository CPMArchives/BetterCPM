#!/usr/bin/env python3
"""Prove that CONFIG accepts the packaged DISK.FDB under cpmsim."""
from pathlib import Path
import argparse
from test_z80pack_sysgen_install import session
import shutil
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image-dir", type=Path, default=ROOT / "build/z80pack")
    parser.add_argument(
        "--simulator", type=Path,
        default=Path.home() / "projects/git/z80pack/cpmsim/cpmsim",
    )
    parser.add_argument('--workbench',action='store_true',help='also exercise A0:FDB.COM on a full disk')
    args = parser.parse_args()
    image = args.image_dir.resolve()
    simulator = args.simulator.expanduser().resolve()
    with tempfile.TemporaryDirectory(prefix="bettercpm-config-fdb-") as tmp:
        work = Path(tmp)
        shutil.copytree(image / "disks", work / "disks")
        ready = b"Your choice: [ ]\x08\x08"
        trace = session(simulator,work/"disks",[
            (b"CONFIG\r",ready,10), (b"C",ready,10), (b"\r",ready,10),
            (b"D",b"Select drive",10), (b"\x03",b"Configuration options:",10),
            (b"D",ready,10), (b"B",ready,10), (b"C",ready,10), (b"\x03",ready,10),
            (b"B",ready,10), (b"A",b"Device number",10), (b"01\r",ready,10),
            (b"B",ready,10), (b"A",ready,10), (b"S",b"Push ENTER",10),
            (b"\r",ready,10), (b"B",ready,10), (b"C",ready,10),
            (b"S",b"Push ENTER",10), (b"\r",ready,10),
            (b"\x03",ready,10), (b"\x03",b"A0>_ ",10),
            *([(b"CONFIG\r",ready,10), (b"D",ready,10), (b"X",b"Entries: 108",10),
               (b"Q\r",b"A0>_ ",10)] if args.workbench else []),
            (b"BYE /Y\r",b"System halted",10)])
        for marker in (b"Dev  Drives  Device description", b"00:  A       ",
                       b"Compatible disk formats", b"Access Matrix 40T SS", b"[B]  01  MMF001",
                       b"Logical drive", b"Disk configuration changed", b"[B]  --"):
            assert marker in trace, (marker,trace[-2200:])
    print("PASS: CONFIG selects and attaches a packaged FDB descriptor under cpmsim")


if __name__ == "__main__":
    main()
