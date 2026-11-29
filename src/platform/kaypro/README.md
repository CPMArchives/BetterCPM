# Kaypro II / IV (1983) engineering port

One platform implementation, two build profiles and disk sets. Both boot the
common BetterCP/M BDOS/CCP and checked reconstruction machinery. Emulator
engineering acceptance is separate from release qualification or physical
hardware support. The later 1984/2X family and Kaypro 10 are outside scope.

## Selected hardware and media

| Item | Kaypro II | Kaypro IV (4/83) |
| --- | --- | --- |
| Kaypro ROM | 81-149c | 81-232 |
| Drives | Two SS/DD | Two DS/DD |
| Physical layout | 40 cylinders, 10 sectors/side, 512 bytes/sector | Same, two sides |
| Sector IDs | 0–9 | 0–9 side zero; 10–19 side one |
| Native physical capacity | 204,800 bytes | 409,600 bytes |
| Reserved cylinders / CP/M logical SPT | 5 / 40 | 3 / 80 |
| Allocation block / allocation blocks | 1 KiB / 175 | 2 KiB / 185 |
| Directory entries | 64 | 64 |
| Unloaded loadable COM capacity | 57,344 bytes | 57,344 bytes |

The engineering build emits VirtualKaypro `.logdisk` images with a 128-byte
emulator footer. Release packages remove that footer and distribute the exact
raw sector payload as `.img` files. The raw files contain 40 cylinders with
one or two heads, ten 512-byte sectors per head, and continuous sector IDs
across sides on the IV. Their sector order is cylinder/head/sector ID. The
accompanying FlashFloppy `IMG.CFG` describes sector IDs and physical interleave
3; CP/M filesystem skew remains zero. The cpmtools view uses 512-byte physical
sectors and the BetterCP/M-specific reserved-track count. See
[`docs/platform/KAYPRO-INSTALLATION.md`](../../../docs/platform/KAYPRO-INSTALLATION.md)
for the media package formats and
[`docs/platform/KAYPRO-DISK-IMAGE-FORMAT.md`](../../../docs/platform/KAYPRO-DISK-IMAGE-FORMAT.md)
for the separate provenance of sector IDs, byte order and physical interleave.

## Implementation

The stock ROM reads its parameter record at FA00H, loads records 1–7 at
E300H, then enters E400H. Records 1–2 hold the common BCST/startup record.
A stub at record 3 removes ROM/video and copies stage two to 1000H. Stage two
loads the shared resident from records 8–59. The remaining checked carriers
retain the common 160-record surface. No original CP/M BIOS code is copied.

`kaypro-ii` and `kaypro-iv` move the BIOS start down 256 bytes and file-loader/
table starts down 160 bytes, preserving the TPA floor and common BDOS base.
Two DPHs have separate fixed 64-byte bindings and share a 32-byte active ALV; the shared BDOS
rebuilds the ALV on context changes. Two independent 16-byte CSVs and a
protected 512-byte staging buffer occupy a checked 736-byte table region below resident state. Every component
retains its independent assembly/placement limit and private identity.

The console is the early 80 × 24 mapped display, with CR/LF, backspace,
clear, scroll and basic ESC= addressing. Screen output switches to a protected
stack before enabling the low-memory overlay, then restores the latch and
caller stack. Full terminal/control-code qualification is still pending.
The shared ADM3A, VT52 and ANSI personalities have native mapped-video renderers.
They share the BIOS cursor coordinates, copy only visible cells across the
128-byte row stride, preserve latch/IFF, and run mapped intervals on a private
high-memory stack. TCAP 2.0 provides absolute positioning, erasure and the
personality's supported rendition. Each module carries the Kaypro backend bit
64 and the exact private resident binding. Other-platform and public native
MCON providers are refused. ANSI retains the shared streaming grammar, with
reverse video and conceal projected onto the monochrome display.
There is no clock provider.

The early latch is at 1CH: bit 7 maps ROM/video, bit 6 controls the motor,
bit 5 density, bits 0–1 select drives and bit 2 selects the IV's side.
Unrelated latch bits are retained. FDC registers are 10H–13H; keyboard data/
status are 05H/07H. Initialization uses the stock ROM's SIO setup.

The controller's NMI signal is gated by HALT. The final adapter never HALTs
while servicing I/O: a 54-cycle INI/OUTI polling path transfers bytes with
bounded waits and leaves the FCB/NMI overlap at 0066H untouched. It preserves
caller interrupt state. Reads stage before changing DMA; writes first read the
physical sector, replace one quarter, then write it through. Drive head
positions are cached independently, restoring on first use or a failed seek.
Read completion checks not-ready, record-not-found, CRC and lost-data status;
the write-protection/record-type bits do not make a successful read fail.
Writes retain write-fault and write-protection checks. This permits reading
write-protected media with the supplied controller.

## Emulator correction

The defect, guest-level and controller-level reproduction steps, proposed
patch, and report status are documented in
[`docs/platform/KAYPRO-VIRTUALKAYPRO-DRQ-ISSUE.md`](../../../docs/platform/KAYPRO-VIRTUALKAYPRO-DRQ-ISSUE.md).

The supplied VirtualKaypro JAR is left unchanged. `compile_harness` builds a
private override of WD1793 from the supplied `vkaypro.tgz`, adding status-bit
assertion/clearing in `raiseDrq` and `lowerDrq`. Without this correction, writes
raise the DRQ signal but never set the corresponding controller status bit.
This prevents a real-hardware polling driver from observing write readiness.

The source revision is pinned by SHA-256. Its unmodified compiled class is
byte-identical to the supplied JAR class. `FdcDrqCheck` runs with original and
corrected classpath precedence, reproduces the original defect, and requires
correct assertion and consumption after the fix. Provenance records both
results and the source/runtime hashes. CPU, ROM, mapping, disk image, and
controller implementation otherwise remain the installed emulator. No guest
memory-write or host disk-service shortcut is exposed by the harness.

The override is an engineering test dependency. Upstream contribution and
redistribution conditions must be resolved before packaging an emulator;
no upstream binary, ROM or original disk is vendored here.

## Reproduce

Requires Java 21/JDK, Python 3.9+, `~/bin/z80asm`, cpmtools, and the supplied
VirtualKaypro installation at `~/CPM/VirtualKaypro` (including source archive,
ROMs and original disks).

```sh
python3 -B tools/test_kaypro_hardware.py --output build/kaypro-hardware
python3 -B tools/build_kaypro.py --model II --work build/kaypro-ii
python3 -B tools/build_kaypro.py --model IV --work build/kaypro-iv
python3 -B tools/test_kaypro_system.py \
  --image-dir build/kaypro-ii/profiles/kaypro-ii/kaypro/build/kaypro \
  --output build/kaypro-ii-checks
python3 -B tools/test_kaypro_guards.py \
  --image-dir build/kaypro-ii/profiles/kaypro-ii/kaypro/build/kaypro \
  --output build/kaypro-ii-guards
```

Repeat acceptance with the IV profile's image directory. Test runners use
fresh private writable copies and relative disk filenames because attachment
options split on whitespace. They retain control transcripts, screens, CPU
states, hashes and results; original media remain unchanged.

Launch a graphical engineering session with private writable disk copies:

```sh
python3 -B tools/launch_kaypro.py \
  --image-dir build/kaypro-ii/profiles/kaypro-ii/kaypro/build/kaypro
```

Add `--utility-disk 1` to mount the HELP/NOAH utility disk in B: immediately.
The launcher prints a reusable `Launch.command` for that session. Its changes
persist in the private session disks. `--prepare-only` creates the session and
launcher without opening a GUI. The default saved startup command runs
`SUBMIT STARTUP`, displaying `BetterCP/M 1.3 - Kaypro II/IV` before returning
to the command prompt. Use `:VER /BANNER` to display it again. The clean
cold-boot path is qualified for both profiles by
`tools/test_kaypro_startup.py`.

## Configuration and installation

`CONFIG /SHOW` discovers the two physical and logical drives. Function 181
publishes ABI 5 with cardinalities 2/2. Its checked overlay validates complete
80-byte requests, supports physical/logical queries and identical setters,
and refuses geometry changes, unbinding, formatting and extended operations.
Existing four-drive builds retain their original default validation spans.
The matching Kaypro CONFIG uses the shared startup, IOBYTE and PDS menus;
physical/logical editors are omitted for this fixed-format milestone.

```text
CONFIG /SHOW
CONFIG /STARTUP="HELLO"
CONFIG /IOBYTE=85
CONFIG
SYSGEN B:
```

Startup/IOBYTE saves require the normal confirmation. PDS changes are pending
until saved through CONFIG's S/A menu and applied at the next cold boot.
The live owners/routes remain unchanged during editing and saving. Before
configuration work, the utility checks the boot disk's private identity;
saved resident/operand fingerprints and the shared BCST validator retain
their existing roles. `/DEFAULT` retains the shared interactive pending-save
behavior, restoring the sample `SUBMIT STARTUP` command.

The native SYSGEN variant accepts only `SYSGEN B:` from user zero and requires
an empty, already formatted matching disk in B:. It is not a formatter,
in-place updater, disk-format converter, or package import/export utility.
It checks all directory slots, including nonzero users, and the last logical
record before the first write. The complete 160-record source surface is
validated against its build CRC with only BCST and the cold IOBYTE operand
normalized. The shared BCST validator separately validates saved commands/PDS
and the cold route must retain the CRT console.

A generated manifest preflights every source file. SYSGEN's own on-disk image
is CRC-sealed to a fixed value, so it is verified rather than learned. Three
file passes preflight A:, copy in 4 KiB batches to B:, then independently
reopen/verify B:. The target boot parameter record is invalidated before
modification; reserved records 1–159 are written/read back, and record zero
is the final commit. Saved startup/PDS/IOBYTE settings are inherited. Source
and destination files are compared independently by the host acceptance.
Raw BIOS operations preserve the previously selected BIOS drive, DMA, track
and sector so that file cleanup retains the correct BDOS context. Failure
cleanup deletes only manifest names on the initially empty target; loss of
power/physical hardware failure is not covered by the emulator acceptance.

## Scope and remaining work

The engineering System Disk includes the checked CCP/CPX, caches,
CONFIG/PDSCONF, SYSGEN, DUP, STAT, PATH/NDR, batch support, RSX/ECHO, native
ADM3A/VT52/ANSI and qualification probes. The same build produces separate data
utility disks from the canonical portable utility builders: three SS disks
or two DS disks. Runtime companions stay with HELP and NOAH. Each disk is
fitted using the actual native allocation and directory limits; the manifest
records its full image hash and every CP/M-padded file hash. Utility disks
have no boot parameter record and should be mounted in B: after booting the
System Disk. Keep a blank B: disk for SYSGEN instead of installing over a
utility disk.

For full-screen HELP, use `RSX LOAD ANSI` (or ADM3A/VT52) and mount utility disk 1 in B:.
Use `PATH /A B0:` to find utilities and their overlay/library companions;
then run `HELP` or `HELP HELP`. `RSX UNLOAD ANSI` (or ADM3A/VT52) returns the
unloaded 56 KiB floor. The display is optional, not permanently reserved.
Utility identification queries cover the shipped COM collection. Functional
acceptance covers HELP frames, binary PIP/COMPARE/MD5SUM, NOAH archive and
PATH-overlay operations, ERA, SUBMIT, and TIME's missing-provider result;
identification alone does not qualify all commands or options.

Physical formatting, cross-format interchange, broader utility/terminal
qualification, corresponding source/license companions and release packaging
remain separate work.
No new geometry is advertised as writable.

`SYSBUILD` is not shipped: the common checked-build implementation refuses
native packaging before its component walk. The checked host builder creates
the initial system, and native `SYSGEN B:` creates another installed system.

## Native disk utilities

The System Disk includes the matching `DUP.COM`. Both profiles use the common
disk walker with a fixed Kaypro adapter. The adapter checks the resident's
exact private identity before accessing private BIOS context fields, and
restores drive/DMA/track/sector around each complete BIOS record operation.
The public BIOS descriptor exposes its existing 512-byte staging buffer for
the walker's read cache; it advertises no physical formatter.

```text
DUP /INIT B:
DUP /COPY A: B:
DUP /CHECK B:
DUP /H
```

`/INIT B:` requires current A0: and matching, already formatted media. It
reads the last logical record and the entire directory before confirmation,
invalidates and verifies the boot record first, then empties and independently
read-verifies all sixteen directory records. It retains old file data and is
neither a physical format nor a secure erase. An initialized disk can be used
as the empty target for `SYSGEN B:`.

`/COPY A: B:` copies and verifies the full native disk, including system and
free sectors. The destination boot record remains zero until all surfaces
have been verified, then the original boot record is written and independently
read back. An interrupted copy leaves the destination unbootable. Drive A:
is protected from destructive operations. `/CHECK A:` or `/CHECK B:` reads
every surface without writing; it can run with ANSI loaded.

Physical `/FORMAT` is refused. In this installed VirtualKaypro revision,
`SectorFloppyImage.writeData` accepts but discards WRITE TRACK bytes. The
unmodified archived source recompiles byte-for-byte to the installed class;
`tools/test_kaypro_format_capability.py` reproduces that identification.
No physical-format acceptance is claimed for this backend or real hardware.

Run `tools/test_kaypro_disks.py --image-dir IMAGE --output FRESH_DIRECTORY`
for initialization, whole-disk cloning/cold boot, interruption, read-only
checking, declined confirmations, missing/write-protected media and binding/
current-location refusal checks. All mutations use disposable copies.
See [disk utility evidence](../../../docs/engineering/evidence/2026-11-29-kaypro-disks/README.md).

See [configuration/install evidence](../../../docs/engineering/evidence/2026-11-28-kaypro-admin/README.md)
for the retained two-model administration checks.

See [initial hardware evidence](../../../docs/engineering/evidence/2026-11-28-kaypro/README.md)
for the first HALT/NMI prototype, and [current core evidence](../../../docs/engineering/evidence/2026-11-28-kaypro-core/README.md)
for bounded polling, common-core boot and engineering acceptance.

## ANSI engineering acceptance

The ANSI backend fits a 1,761-byte complete display path under the existing
1,792-byte limit; its payload is 1,506 bytes and ordinary allocation is
1,536 bytes. It uses the same exact private MCON bit-64 binding and protected
mapping discipline. The 23-byte private mapped stack has a checked guard and
one untouched spare byte, bounding the tested mapped call depth to 22 bytes.
The builder rejects a BIOS whose X/Y fields no longer have the required
adjacent layout. The caller/helper allowances remain unchanged.

The comparison suite runs the established native CRT ANSI controller on an
independent Z80 CPU core as its reference. It compares all 1,920 cells, cursor
coordinates and parser/rendition/wrap/margin/save state with real Kaypro
execution for 22 cases. Guest streams are verified byte-for-byte after
assembly, and progress is observed above the low-memory overlay. This covers
all erase modes, narrow and bottom scrolling regions, delayed wrap, reusable
saved cursors, atomic SGR validation, conceal, bounded/malformed strings,
saturated motion, partial CSI across calls, direct operations and invalid
coordinates. It also checks underlying RAM, stack, IFF and latch preservation.

The reference-only test dependency is the existing z80pack CPU source at
`~/projects/git/z80pack` and a C compiler. It is not used to provide Kaypro
hardware or disk services. Reference source/binary/CPU hashes and exact
results are retained with [ANSI evidence](../../../docs/engineering/evidence/2026-11-28-kaypro-ansi/README.md).
