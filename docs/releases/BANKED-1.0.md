# BetterCP/M Banked 1.0

19 December 2026 · cpmsim reference system
This kit targets z80pack cpmsim with three memory banks and a 62 KiB TPA.
It has been tested on macOS. Use disposable data.

## Start

Extract the whole ZIP to a writable directory. In Terminal, change to the
extracted folder. Use Python 3, make, a C compiler and macOS codesign
(Command Line Tools). The first start builds the included patched simulator.

    shasum -a 256 -c SHA256SUMS
    sh Start.command

Press Return at the recovery prompt. At B31> try DIR, STAT MEM and BIG.
Expect 63,488 TPA bytes. Type EXIT to halt. Launch again to reuse your
disks. Run one session at a time. Never edit factory images.

The default is basic/abi2/8000. To try another console, NDR ABI or MMU
split use e.g. `sh Start.command ansi/abi2/C000`. Combine basic or ansi,
abi1 or abi2 and 8000 or C000. Each has its own state directory.
After shutdown, back up the complete state directory. To reset a profile,
move its disks directory elsewhere before restarting. Keep the sixteen
images and map together. Do not mix profiles or import Standard system disks.

## Disk safety and compatibility

Start with a clean set. Never reuse RC1 system images. Banked 1.0 rejects stale
direct reads and writes after BDOS file I/O, drive selection and resets.
A direct caller should select the drive with BIOS SELDSK, check for a
nonzero return and explicitly set track, sector and DMA. Status 1 means
the transfer failed. Re-establish the full address before retrying.

Treat the Function 31 disk parameter block as a read-only snapshot.
Public BIOS hooks cannot reliably filter BDOS disk traffic.
The absent-drive test passed. Six required BIOSTEST cases still fail on
each split. Function 31 refreshes its disk parameter block, and BDOS
does not call through the public BIOS disk jumps. Function 13 returns
zero even with dollar-prefixed files on A.
See source/docs/releases/BANKED-1.0-RELEASE-NOTES.md and
source/docs/engineering/2.0-STAGE-7.md. Some engineering references point
to additional material in the repository at the revision in RELEASE.json.

## Rebuilding the disks

With the project's z80asm and cpmtools installed, run from source/

    for variant in basic ansi; do
      python3 -B tools/build_banked_modules.py "$PWD/profile" --demo "$PWD/demo" \
        --monitor "$variant" --output "$PWD/rebuilt/$variant" || exit 1
    done
    diff -qr rebuilt ../factory

The kit contains prepared profile inputs and demo disks. Independent
qualification also needs the external compatibility suite and period tools.
The simulator source in runtime/ already incorporates the repository patches.
See licenses/ for terms and source/NOTICE for attribution.
