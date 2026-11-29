# BetterCP/M 1.3 — IMSAI Z80 / FIF

IMSAI is a published additive platform package for **OS 1.3**.
[Publication and verified downloads](../releases/evidence/imsai-8-publication/README.md)
bind it to the qualified IMSAI-7 bytes. Existing 1.3 downloads and version assignments stay
unchanged. The target is the pinned serial-only z80pack `imsaisim`, **Z80**,
64 KiB nonbanked RAM, MPU-A ROM, SIO-2 and four 8-inch single-density FIF drives.
The default maximum loadable COM is **57,344 bytes (56 KiB)**.

## Start the media package

Extract all of `BetterCPM-1.3-IMSAI.zip`. Python 3 is required. On macOS arm64,
run `Run-IMSAI.command`, or from any supported host run:

```sh
python3 Run-IMSAI.py
```

The macOS arm64 executable is bundled. On other hosts the launcher builds the
pinned simulator offline using a C99 compiler and make; those host builds need
their own runtime validation. No graphics libraries or network access are needed.
The emulator is Z80-only; 8080 execution is outside the port.

First launch creates a writable `Session` with System on A, blank Work on B,
Utilities-1 on C and Utilities-2 on D. Every session image is preserved across
ordinary launches. Templates in `Media` are never used as writable drives.
The ROM boots the System, and the startup banner identifies IMSAI. Try:

```text
DIR
STAT MEM
PATH C0: D0:
HELP PIP
```

Use `BYE /Y` to exit. Basic console mode offers HELP's `Choice (< > Q)` prompt;
press Q to return. For a full-screen personality, load a matching module from
an available utility volume, for example `RSX LOAD C:ANSI`, then `HELP PIP`.
`RSX UNLOAD ANSI` returns its allocation; `STAT MEM` verifies the capacity.
Keep HELP/LBR, FDB/OVL and NOAH/OVL companions together. `Media/collection.json`
records the exact volume contents and file hashes.

With the emulator stopped, select Utilities-3 explicitly:

```sh
python3 Run-IMSAI.py --d Utilities-3
```

The launcher backs up replaced working utility images under `Session/Backups`
using their content hashes. Selecting the same mounted volume preserves its
edits. A/B are never replaced by utility selection. `--session PATH` selects
another persistent session; moving the old Session folder aside starts fresh.
`--emulator PATH` selects an existing compatible simulator.

## Console and devices

The first SIO-2 channel uses data port 02h and status port 03h (receive bit 1,
transmit bit 0). The default CRT console is serial. `STAT RDR:=TTY:` selects the
same serial input stream as a normal reader. READER clears parity; for example,
D2h becomes ASCII 52h. PTR/UR1/UR2 are absent and return immediate Ctrl-Z. PUNCH
is a sink; LIST CRT is available. No physical paper device is claimed.

IMSAI-6 qualification covers exact DRI physical-error Ctrl-C behavior, including
entry through the public page-zero WBOOT jump, restored caller drive/user,
IOBYTE and packed page-4 state. CTRL-C aborts the failed operation; another key
ignores a reported final error. FIF completed errors get ten retries after the
initial request. Failed reads preserve caller DMA.

## Disk formats, installation and saved settings

Physical geometry is fixed at 77 cylinders, one FM side, 26 sectors of 128 bytes.
FIF sector IDs must be 1–26; sector zero, out-of-range tracks/drives and DMA wrap
are rejected before I/O. `FF80h` is the highest valid 128-byte DMA start.

Runtime **ABI-5 formats remain supported** within that physical envelope:
permuted/skewed sector IDs, 1–16 KiB blocks, up to 128 directory entries,
reserved-track changes and validated physical assignment/disconnect on B–D.
A accepts only an identical binding; formatting physical A is protected even
through aliases. Unsupported density, sector sizes, sides and banking return
an error without committing the candidate. `DISK.FDB`, compiled from
`src/platform/imsai/IMSF77.FDF`, includes default, IBM 3740, 2 KiB-block and
reverse-ID profiles. Do not treat this as fixed logical-format-only media.

Native SYSGEN installs matching `SYSTEM.SYS` on compatible media while preserving
its populated filesystem; it also supports disk cloning and package export.
Follow `SYSGEN /HELP`, select the intended destination, then verify by cold boot.
CONFIG saves startup, IOBYTE, supported bindings and command-environment owner
sizes. `CONFIG /SHOW` displays live/saved settings. For example:

```text
CONFIG /LOGICAL=B /PHYSICAL=2 /FORMAT="IMSAI IBM 3740 243K"
```

Use CONFIG's save menu for persistence; SYSBUILD/SYSGEN packages and private
helpers must come from this same source/media set. Default PDS is HISTORY 192,
MCL Off, VAR Off (204 bytes including metadata). Enabling owners or loading
RSXs costs memory. Foreign original DRI XSUB temporarily reserves its pages;
its release path restores the 57,344-byte capacity. No hidden RAM is used.

## Rebuild and reproduce

Download matching `BetterCPM-1.3-IMSAI-Source.zip` and verify both archives with
`SHA256SUMS-IMSAI-1.3.txt` and `IMSAI-RELEASE.json`. Source includes original
notices, native prepared inputs and a verified offline z80pack snapshot pinned
to `91fd28eb04e675c2127df88ed3f40675e15282e2`.

From the Source folder:

```sh
python3 -B tools/imsai/prepare.py --output /fresh/imsai-emulator
python3 -B tools/build_imsai.py --release --collection --work /fresh/imsai-os
```

The guest builder requires cpmtools and z80asm 2.1 at `~/bin/z80asm`. The recorded
macOS arm64 assembler executable is supplied under `Host/prebuilt` for exact
native rebuilds. Its hash is recorded; its exact source revision is unknown.
Compatible pinned upstream assembler source is also supplied and can be built
with `make -C /fresh/imsai-emulator/z80asm`; another tool/compiler build can have
a different executable hash and therefore a different private build identity.
The emulator's offline build reproduces the qualified executable exactly on
the recorded host. No historical CP/M reference disks are part of the product.

Outputs are under `/fresh/imsai-os/profiles/imsai-fullram/imsai/build/imsai`.
See [release readiness](../releases/IMSAI-1.3-READINESS.md) and the packaged
Evidence receipts for exact-media gates and the 430 required compatibility rows.
The independent qualification suite and original reference media are separate
test inputs. Public address differences between the two OS layouts are excluded
from normalized DRI state comparisons; public WBOOT interception is tested.

Qualification is for this pinned emulator configuration. Physical IMSAI systems,
other controllers, graphics, auxiliary serial and arbitrary foreign resident
hooks are not broadly qualified. The shared-core fixes are part of this IMSAI
source; this does not rebuild or requalify other frozen platform releases.
