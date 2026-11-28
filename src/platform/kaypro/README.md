# Kaypro II / IV (1983) engineering port

One platform implementation, two build profiles and disk sets. Both boot the
common BetterCP/M BDOS/CCP and checked reconstruction machinery. Emulator
engineering acceptance is separate from release qualification or physical
hardware support. The later 1984/2X family and Kaypro 10 are outside scope.

## Selected hardware and media

| Item | Kaypro II | Kaypro IV (4/83) |
| --- | --- | --- |
| VirtualKaypro model / ROM | II / 81-149c | IV / 81-232 |
| Drives | Two SS/DD | Two DS/DD |
| Physical layout | 40 cylinders, 10 sectors/side, 512 bytes/sector | Same, two sides |
| Sector IDs | 0–9 | 0–9 side zero; 10–19 side one |
| Native physical capacity | 204,800 bytes | 409,600 bytes |
| Reserved cylinders / CP/M logical SPT | 5 / 40 | 3 / 80 |
| Allocation block / allocation blocks | 1 KiB / 175 | 2 KiB / 185 |
| Directory entries | 64 | 64 |
| Unloaded loadable COM capacity | 57,344 bytes | 57,344 bytes |

VirtualKaypro's cylinder-major `logdisk` format appends a 128-byte footer.
The footer is emulator metadata, not guest capacity. The generated cpmtools
view uses the physical 512-byte sector length; the host 128-byte synthetic
geometry was not usable for these images with the installed LibDsk.

## Implementation

The stock ROM reads its parameter record at FA00H, loads records 1–7 at
E300H, then enters E400H. Records 1–2 hold the common BCST/startup record.
A stub at record 3 removes ROM/video and copies stage two to 1000H. Stage two
loads the shared resident from records 8–59. The remaining checked carriers
retain the common 160-record surface. No original CP/M BIOS code is copied.

`kaypro-ii` and `kaypro-iv` move the BIOS start down 256 bytes and file-loader/
table starts down 96 bytes, preserving the TPA floor and common BDOS base.
Two DPHs share an immutable DPB and a 32-byte active ALV; the shared BDOS
rebuilds the ALV on context changes. Two independent 16-byte CSVs and a
protected 512-byte staging buffer fit below resident state. Every component
retains its independent assembly/placement limit and private identity.

The console is the early 80 × 24 mapped display, with CR/LF, backspace,
clear, scroll and basic ESC= addressing. Screen output switches to a protected
stack before enabling the low-memory overlay, then restores the latch and
caller stack. Full terminal/control-code qualification is still pending.
No integrated display personality is admitted yet; other-platform MCON
providers are explicitly refused. There is no clock provider.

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

## Emulator correction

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

The launcher prints a reusable `Launch.command` for that session. Its changes
persist in the private session disks. `--prepare-only` creates the session and
launcher without opening a GUI. No automatic banner is configured; use
`:VER /BANNER` or `SUBMIT STARTUP` to display the sample banner explicitly.

## Scope and remaining work

The engineering image includes the checked CCP/CPX, caches, STAT, PATH/NDR,
batch support, RSX/ECHO and qualification probes. It is a bring-up collection,
not the final System/Utilities disk sets. Geometry discovery/setters, CONFIG,
SYSGEN, DUP/SYSBUILD, disk interchange/installation, broader utility and screen
qualification, final sign-on/startup configuration and release packaging remain.
Function 181 reports no descriptor and unsupported setters. No unimplemented
geometry behavior is advertised.

See [initial hardware evidence](../../../docs/engineering/evidence/2026-11-28-kaypro/README.md)
for the first HALT/NMI prototype, and [current core evidence](../../../docs/engineering/evidence/2026-11-28-kaypro-core/README.md)
for bounded polling, common-core boot and engineering acceptance.
