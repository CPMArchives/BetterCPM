# Kaypro II/IV native ANSI engineering acceptance

28 November 2026. Emulator engineering acceptance; not a release or
physical-hardware qualification. This extends the earlier common-core,
administration and native ADM3A/VT52 evidence without changing those records.

## Implementation and footprint

The shared ANSI grammar now links to a Kaypro fixed-cell renderer. It retains
all existing parser, wrap, rendition, margin and cursor-save behavior. The new
renderer handles 80 visible cells per 128-byte video row, region movement,
erasure, reverse video and conceal. The builder uses the exact bound BIOS raw
input vector and checks the adjacent BIOS X/Y fields. MCON bit 64 and private
resident binding rules are unchanged; there is no new frontend ABI.

ANSI payload: 1,506 bytes. Ordinary module allocation: 1,536 bytes including
its two runtime service records, inline cache footer and page rounding. With
the 159-byte application helper, two BIOS cursor bytes and the existing
32-byte call-site/32-byte stack allowances, the complete display path is
1,761 bytes against the unchanged 1,792-byte limit. No permanent resident
space is reserved. The 23-byte private mapped stack retains its guard and
an unused spare byte in every compared case, bounding tested depth to 22.
Caller IFF, system latch and low RAM are preserved.

## Exact comparison

`test_kaypro_ansi.py` runs the established contiguous CRT ANSI renderer and
shared grammar on the independent z80pack Z80 CPU core. The Kaypro receives
identical operation/byte streams through ordinary guest execution on its
actual emulator CPU, memory mapping and video device. The CPU reference does
not supply any Kaypro hardware, memory write or disk-service shortcut.
Reference expanded-source/binary/shim/CPU hashes and expected results are
retained per model. Assembled guest stream bytes are checked against their
Python inputs, avoiding assembler source-line truncation. A high RAM progress
byte remains readable outside the video/ROM mapping.

All 1,920 visible cells, cursor coordinates and parser/rendition/wrap/margin/
saved-cursor state match in 22 cases on each model:

- Normal, reverse and concealed text.
- Suffix, prefix and whole-screen/line erasure (J/K modes 0/1/2).
- Forward/reverse scrolling in middle, two-row and bottom regions.
- Delayed wrap and repeated cursor/rendition save/restore.
- Atomic valid/invalid extended SGR groups.
- Bounded CSI, OSC/DCS strings, cancellation and saturated motion.
- Partial CSI across calls with intervening direct operations.
- Direct positioning/rendition and invalid-coordinate rejection.

Every phase checks the full 3,072-byte low-RAM shadow and low-stack sentinel,
as well as the private mapped-stack guard/spare. The guest checks IFF and
latch retention. ANSI then survives ECHO load/call/unload reconstruction and
renders real HELP, enters Reading topics, returns to the index and exits.
Unloading restores the 57,344-byte unloaded COM floor.

## Integrated cohort

The final images include all three native personalities and 27 system files.
The complete earlier ADM3A/VT52 display suite is repeated with the progress
byte outside the overlay. Core and CONFIG/SYSGEN suites pass on both models,
including independent verification of installed files and configured reserved
records, installed cold boot, settings inheritance and refusal checks.

PIP, COMPARE, MD5SUM, NOAH add/test/extract with PATH overlay lookup, ERA,
TIME and two-command SUBMIT pass with ANSI loaded. Independent host extraction
checks both copied and archive-restored binary data. Unloading ANSI restores
the TPA floor. Utility disk layout remains three SS or two DS data disks.

Identification evidence is reused only for the 29 same-model COM files whose
CP/M-padded hashes exactly match the prior accepted utility set. STAT alone
has a new private build binding and is queried freshly on both models. The
reuse report records every file hash and the baseline result hash. This is
identification reuse, not a claim of complete option qualification.

The raw BDOS/CCP remain identical between II/IV (`shared-core.json`). Eleven
build-profile, three configuration-validation and one geometry tests pass.

## Reproduce

Build fresh profiles with `tools/build_kaypro.py --model II` and `--model IV`.
For each resulting IMAGE directory run:

```sh
python3 -B tools/test_kaypro_ansi.py --image-dir IMAGE --output FRESH-ANSI
python3 -B tools/test_kaypro_display.py --image-dir IMAGE --output FRESH-DISPLAY
python3 -B tools/test_kaypro_system.py --image-dir IMAGE --output FRESH-CORE
python3 -B tools/test_kaypro_admin.py --image-dir IMAGE --output FRESH-ADMIN
python3 -B tools/test_kaypro_utilities.py --image-dir IMAGE --output FRESH-UTILITIES --workflow-only --display ANSI
python3 -B tools/test_kaypro_version_reuse.py --image-dir IMAGE --output FRESH-VERSIONS --baseline docs/engineering/evidence/2026-11-28-kaypro-display/ii
```

Use the IV baseline for IV. IMAGE is
`WORK/profiles/kaypro-ii/kaypro/build/kaypro`, or the corresponding IV path.
In addition to the adapter's existing JDK/assembler/cpmtools/VirtualKaypro
requirements, the reference comparison needs a C compiler and the local
z80pack CPU source at `~/projects/git/z80pack`. Native image execution still
uses the supplied VirtualKaypro with its scoped write-DRQ correction. No
emulator, original disk or ROM is modified or vendored.

## Remaining work

This closes the initial native ANSI exclusion. Broader terminal/keyboard and
utility option campaigns, DUP/SYSBUILD, formatting, cross-format interchange,
final startup and release packaging/source companions remain separate work.
Emulator redistribution/upstream conditions remain unresolved before bundling.
