# BetterCP/M 1.3 for RomWBW

This distribution is qualified with the included macOS ARM64 build of
romwbw_emu 1.51 and its pinned emu_avw RomWBW 3.5.1 ROM. It boots through the
RomWBW loader and uses standard HBIOS calls. Physical boards, different firmware
versions and nonzero disk slices are outside this release's qualification.

## Download and start

Download `BetterCPM-1.3-RomWBW.zip` and verify it against
`SHA256SUMS-RomWBW-1.3.txt`. The matching source is included inside the package;
`BetterCPM-1.3-RomWBW-Source.zip` is also available separately.

Extract the complete folder and double-click `Run-RomWBW.command`. Keep Host,
Media and Source together. No Python, separate emulator installation, network
connection or real hardware is needed to run the bundled macOS host. The launcher
finds its own files, including when the folder path contains spaces.

Try `DIR`, `VER`, `HELP`, or `HELLO`. The combined System image contains the
portable utilities, editors, compression/archive tools and ZSM4/LINK toolchain.
There is no separate utility disk to mount for ordinary use.

All guest control keys are available by default. Close the terminal window to
stop the emulator; its signal handler flushes disk changes. For an optional
debugger key, start the launcher from Terminal with `--escape=^]`, then press
Ctrl-] and enter `quit`. That optional key is reserved by the host while enabled.
Run only one emulator against a given set of writable disk images.

## Disks and configuration

Every disk is 8,519,680 bytes: an 8 MiB filesystem plus a 128 KiB reserved system
surface, with 512-byte physical sectors. The filesystem has 4 KiB allocation
blocks and 512 directory entries. This release uses base LBA zero with no MBR.

| Logical drive | Supplied media | HBIOS unit |
| --- | --- | ---: |
| A: | Firmware-selected boot disk, initially System.img | 2 initially |
| B: | B.img work disk | 3 |
| C: | C.img work disk | 4 |
| D: | D.img work disk | 5 |

A: is protected against rebinding and formatting. Its filesystem remains
writable so CONFIG and normal file operations can save changes. B/C/D start
unbound. Bind the work disks as needed:

```text
CONFIG /LOGICAL=B /UNIT=3 /SAVE
CONFIG /LOGICAL=C /UNIT=4 /SAVE
CONFIG /LOGICAL=D /UNIT=5 /SAVE
CONFIG /SHOW
```

A save records all three live mappings and preserves saved IOBYTE. Duplicate
bindings, unsupported capacity and unavailable devices are rejected. Firmware
rediscovers A: on every cold boot. An unavailable or duplicate saved work-disk
mapping remains unbound without preventing the system disk from booting.

The standard unloaded maximum COM capacity is 57,344 bytes (56 KiB). Optional
resident extensions reduce it. Banked memory supplies sector staging; this
release does not introduce banked RSX execution.

## Formatting and installation

The supplied work images already have empty CP/M directories. To initialize a
bound disk later, use `FORMAT B:` (or C:/D:) in user zero and type the displayed
drive and colon to confirm. This removes all directory entries in every user
area and invalidates the boot record. It preserves former file-data bytes;
it is not secure erasure or low-level physical formatting.

`SYSGEN B:` installs the matching system onto an empty bound target. It refuses
nonempty targets, verifies source and copied files, reads back system sectors,
and commits boot metadata last. It preserves startup/PDS/IOBYTE settings and
starts the installed B/C/D mappings unbound. It is not an in-place upgrade.

To boot the newly installed disk, stop the emulator and launch with `--boot=3`
(or the HBIOS unit actually used). That firmware boot device becomes A:.

## Saved system packages

```text
SYSGEN A: C:BACKUP.SYS
SYSGEN C:BACKUP.SYS B:
```

The first command exports the complete reserved system surface; existing files
are refused. The second imports it onto an empty bound target. Import also
requires the matching filesystem dependency files on boot A:. The package is a
system snapshot, not a backup of user files. Copy user files separately.

The BCSY 3/3 package format is specific to this RomWBW target. Admission checks
layout, build identity, bindings, checksums, immutable code, saved settings,
mirrored startup/PDS records and exact length. It does not provide cryptographic
authentication. CONFIG continues to edit the shared startup command and pending
PDS choices; saved settings take effect on cold boot as reported by CONFIG.

## Terminal personalities and editors

`RSX LOAD ANSI`, `RSX LOAD VT52` or `RSX LOAD ADM3A` selects an integrated
personality. Unload the current personality before selecting another.

TED also needs the typed SCRN provider:

```text
RSX LOAD ANSISCRN
RSX LOAD ANSI
TED B:NOTES.TXT
```

TED's command prompt supports `SU /old/new/`, `W` and `EX`; saving over an
existing file requires confirmation. Ctrl-E reaches the guest in the default
launcher configuration. Consult HELP TED for screen keys and file operations.
After use, unload ANSI and ANSISCRN to recover their resident space. ED provides
the traditional line-editor workflow without a screen provider.

FDB, DUP, SYSBUILD and floppy-format catalogs are not supplied for this fixed
block target. Use CONFIG's block bindings, FORMAT and SYSGEN instead. TIME has no
clock provider in the qualified configuration.

## Source and qualification

The source companion retains the maintained and exact prepared BetterCP/M
inputs, original licensing and ZSM4/LINK companions, both pinned host source
sets, the reviewed CLI CR/LF correction, ROM bank-zero assembly/reproduction
recipe and matching RomWBW 3.5.1 sources. Host/provenance.json records native
build commands. Build the CPU library before the emulator, using the recorded
QKZ80 include/library paths. The bundled emulator sources already contain the
reviewed CLI correction.

The ROM source selection excludes two unrelated prebuilt DIRX copies under the
repository's redistribution rules. The selected ROM source/build scripts are
unchanged. The included ROM is checked against its pinned published checksum.

Release evidence binds the exact images, native host and sources. It includes
independent automatic CP/M assertions, interactive console recipes, native
installation/format/package/configuration tests, byte-exact codec and editor
results, shipped-toolchain execution and terminal lifecycle checks. These are
emulator qualification results, not a claim that every item in the independent
suite's full hardware/external-provider ledger has been exercised.
