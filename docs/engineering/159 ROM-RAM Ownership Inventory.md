# 159 — ROM/RAM Ownership Inventory

Date: 2026-09-27  
The 1.x cpmsim relocation is complete. See the [protected-ROM coverage audit](CPMSIM-ROM-COVERAGE-1.x.md) for the current test results and open checks.

## Purpose

Architecture Specification 27 requires a measured inventory before the ROM
profile assigns final RAM addresses, overlay groups or a protected boundary.
`metadata/rom-ram-ownership.tsv` is that implementation input. It records each
current writable object, its owner and lifetime, its cold- and warm-boot rules,
its storage class, any proposed static overlay group, its immutable template,
and its required disposition.

This increment classifies the current implementation. It deliberately does not
move an object, select final addresses, claim an overlay proof or freeze the
`E300h` planning boundary.

## Measured result

The inventory contains shared and platform-specific objects for both retained
1.0 targets. Seventeen TRS-80 high-memory objects require 2,252 bytes of
relocation. Sixteen z80pack high-memory objects require 2,251 bytes: its disk
adapter has three more bytes of session state, while its host console needs no
four-byte Model 4 cursor state. Both profiles also identify the writable
page-zero ABI and transient reconstruction stack that already reside in RAM.

The three-byte dynamic BDOS gateway at `D501h` is a separate shared RAM object.
Although the historical audit classified its `JP` instruction as code, system
initialization rewrites its target to BDOS or the active RSX chain. It therefore
remains executable RAM under fixed system-gateway ownership. Including it makes
the enforced ROM-profile RAM totals 2,255 bytes for TRS-80 and 2,254 bytes for
z80pack, while preserving the historical relocation totals below.

The 2,252-byte result independently preserves the measured relocation total in
Engineering Specification 130 and the cpmsim ROM qualification assessment:

| Ownership area | Bytes |
| --- | ---: |
| Command-history PDS | 192 |
| System gateway state and stack | 90 |
| BDOS state and stack | 109 |
| Extension state | 5 |
| Disk profiles and session state | 35 |
| BIOS disk and console state | 16 |
| File-stream FCB | 36 |
| Live disk tables | 576 |
| RSX reconstruction profile | 41 |
| Directory buffer | 128 |
| Physical/module/CONFIG workspace | 1,024 |
| **TRS-80 relocation total** | **2,252** |

The z80pack profile replaces the TRS-80 disk and BIOS rows with its own 38-byte
disk state and 12-byte BIOS state, producing its 2,251-byte total.

The table keeps fixed subsystem state, stacks and temporary workspaces distinct
even where later placement may make them physically adjacent. The command
history is the only bounded-PDS object. Candidate overlay names are hypotheses;
they do not establish mutually exclusive lifetimes.

## Enforced checks

`tools/test_rom_ownership_inventory.py` resolves current start and end anchors
from emitted assembler listings and the canonical system layout. It rejects:

- a missing or unrecognized inventory object;
- address or size drift;
- overlapping ranges;
- an unknown storage class;
- an omitted ownership, lifecycle, initialization or disposition field; and
- any change to the measured platform relocation or ROM-profile RAM total.

`tools/build_complete_system.py` checks the TRS-80 profile after regenerating all
resident listings. `tools/build_z80pack_image.py` checks the z80pack profile
against the target-specific listings in its requested output directory. Neither
retained platform can therefore silently accept inventory drift.

The check therefore turns source-layout drift into an explicit ROM-profile
decision. It cannot prove overlay exclusion or stack depth; those require the
later targeted measurements named by the implementation contract.

## Next bounded implementation step

Use this inventory to define the first ROM-profile RAM layout and cold
initializer. Relocation should proceed by natural owner, with a focused test for
each moved group. Workspace overlays and stack reductions must remain unclaimed
until their independent lifetime or high-water evidence exists.

## Model 4 keyboard state update (2026-10-11)

The console now retains a physical matrix slot separately from the translated
character. This adds one mutable byte, bringing Model 4 console state to five
bytes and the current TRS-80 relocation/RAM totals to 2,253/2,256 bytes. The
z80pack totals and the historical measurements above remain unchanged. Compact
shift translation and direct status dispatch keep the BIOS within its existing
638-byte allocation (637 bytes emitted).

Montezuma punctuation support retains five console-state bytes at EBD9h–EBDDh.
Arithmetic key decoding and shared cursor stores reduce emitted BIOS size to
636/638 bytes; relocation/RAM totals and subsystem boundaries stay unchanged.


### BDOS Make qualification update (2026-10-13)

Canonical RC/allocation initialization for reused Make FCBs shares the existing
new-extent initialization and iterator increment code. BDOS is 3,553 bytes
(previously 3,555). Its source live-state range becomes E430h–E474h and its
private stack E475h–E49Ch. Their sizes and ROM-profile RAM placements do not
change. The template source is updated in both ownership and RAM-placement
metadata. Unloaded TPA remains 53 KiB plus one byte.

Measured immutable ROM source is 5,368 bytes, with 7,780 bytes used before the
initializer and 668 bytes spare. After the 22-byte initializer, the pack uses
7,802 bytes with 646 spare. Relocation discovers 754 packed-code references:
432 immutable-ROM and 322 live-RAM targets; all 773 layout words are accounted
for. These measured assertions replace the previous counts without changing
the accepted allocation or public interface.

## Native toolchain qualification correction — 2026-10-24

BDOS implementation 1.10 corrects physical-extent Make handling and eager
sequential-write rollover, while random writes retain their original position.
The shared iterator now handles Open's EXM comparison; S2 filtering remains in
Open. This avoids duplicate comparisons and keeps the correction inside the
existing allocation. Live state and the private stack move down eighteen bytes;
extension live state moves down one byte after a register-equivalent zeroing
sequence accommodates the longer version string. The authoritative ownership
and ROM-template TSVs are refreshed against emitted anchors. State sizes,
stack reservation, relocation totals and ownership classes are unchanged.

The core uses 3,436 bytes. Immutable ROM source is 5,502 bytes; the measured
packed image uses 7,939 bytes with 509 spare. All 790 packed address words and
105 CONFIG overlay words remain checked (470 ROM / 320 RAM targets). All 809
layout words remain accounted with no unresolved or unexplained changes. Exact
size, entry-address and operand-coverage guards are retained and refreshed from
generated artifacts. This records source/address upkeep, not transfer of an
older protected-XIP execution receipt to the changed core.
See [toolchain qualification](Utilities%20Toolchain%20Qualification.md).

## 1.x ownership audit — 2026-12-14

At 1.x commit `5cb74dd2`, fresh Model 4 and cpmsim ROM-compatible builds
exercised all 32 ownership rows. The targets share 21 rows. The audit compared
listing symbols and fixed layout reservations, including the operand words
following `EX_MSP`, `EX_MCALL` and `EX_SCALL`. Four ranges needed correction.
All endpoints below are inclusive.

| Owner | Recorded | Assembled | Bytes |
| --- | --- | --- | ---: |
| Shared BDOS live state | E3C6h–E408h | E3BFh–E401h | 67 |
| Shared BDOS private stack | E409h–E430h | E402h–E429h | 40 |
| cpmsim BIOS disk state | EB64h–EB6Fh | EB63h–EB6Eh | 12 |
| cpmsim monitor binding | EBFEh–EBFFh | EBFDh–EBFEh | 2 |

The BDOS emits seven zero bytes at E42Ah–E430h before `COM_ERR`. Command
state and the numeric path stay fixed. No regions overlap. Model 4 has 27
objects with 2,286 bytes to relocate and 2,289 bytes of ROM-profile RAM.
cpmsim has 26 objects with 2,283 and 2,286 bytes respectively. The ownership
check now reports every range mismatch in one run per target.

The cpmsim template copies the BDOS and BIOS defaults from their corrected
sources. Its reserved BM1 header comes from `ECB_MAGIC` at D650h. D644h is
the first instruction of `SYS_COMSTART`. The four live DPHs start at D794h
and point at the directory buffer at D9FDh. The former D9EDh pointer fell
inside the RSX profile. The template uses the same ownership ranges as the
packer to count the mutable bytes in each resident binary.

The complete Model 4 build and the cpmsim RAM system-track build passed.
The ROM checks verified 16 DPH pointers, the header, cold initialization for
two BDOS targets and byte-exact unrelocated packing. The pack contains 5,488
immutable source bytes, a 2,428-byte template and a 25-byte initializer,
leaving 507 bytes before relocation. The 886 mutable bytes excluded from
the binaries include the three boot-written RSX operands.

The ROM reference inventory stops at D104h (`RSXCONTROL`, the default
helper window). Its two CALL operands are writable in 1.x. Removing them
from the immutable fragments does not provide executable ROM calls. The
[RSX window design](1.3-RSX-WINDOW.md) leaves ROM trampolines for future
work. The packed artifact is non-executable and this audit establishes no
ROM boot or XIP qualification.

## 1.x cpmsim ROM relocation — 2026-12-14

The follow-up to the ownership audit on `1.x` at `a07af9ae` resolves the
D104h stop. D104h is the default helper window. Cold boot computes the
actual window from the saved HISTORY, MCL and VAR sizes. The two calls and
the stack load in the RAM extensions therefore have writable operands.
Dropping those six bytes during packing also shortens three instructions
and breaks relative branches across them.

The packer checks the listing symbols, ownership, opcodes and initial
values. It retains six link bytes at the original instruction widths.
The linker redirects only the three verified sites. Other references to
the same numeric addresses still require independent resolution.

| RAM operand | Default | Live RAM word | ROM instruction | Trampoline |
| --- | --- | --- | --- | --- |
| RX_STACK E4A4h | D501h | D73Ch | ED00h JP FE0Bh | Load SP from (D73Ch), jump to ED03h |
| RX_CALL E4AAh | D104h | D738h | ED06h CALL FE12h | Call the selected helper |
| RX_BASE E4E2h | D104h | D73Ah | ED3Eh CALL FE18h | Call the service resolver |

The stack switch uses a jump so it leaves no return address on the old
stack. Each call trampoline saves HL, loads the target word into HL,
exchanges HL with the saved value on the stack and executes RET. This
consumes two temporary stack bytes and restores HL before the helper
runs. Flags and the original CALL return address survive.

The 1.x ROM profile uses existing RAM reservations for all three words.
The 8,448-byte DF00h–FFFFh image uses 5,488 immutable source bytes, six
link bytes, a 2,428-byte RAM template, 25 initializer bytes, 19 trampoline
bytes and a 34-byte boot entry at FE1Eh. This leaves **448 bytes free**.
The inventory resolves 786 packed words (465 ROM and 321 RAM), 16 DPH
fixups and three stable descriptor words. All 805 are accounted for.
The [cpmsim retry loop](BIOS-RETRY-0392.md#cpmsim) keeps the command in C
and removes two loads of ZP_COMMAND without moving the next routine.
The BOOT and WBOOT system entries at DF20h and DF23h now use relative
branches. This removes two ROM address words and keeps the drive handoff
inside the existing gateway allocation. The system stack remains at
D624h–D643h in RAM.
The BDOS positioning routine reads the current DPH pointer for sector
translation. This adds one live RAM reference within the same code size.
The inverse test restores the original pack including the LD SP opcode.

The cpmsim reloader reads the cold PDS worker from records 84–99. It
checks the full module buffer end address because the relocated buffer
starts within a page. The ROM build independently checks the uncompressed
CCP against the shifted assemblies, then rebuilds its compressed carrier
and worker with the ROM links. The selector reads the live window.
The build renews all 15 helper CRCs after relocation. Checks cover 110
CONFIG words, 47 reloader references, 89 external CCP references and
863 references in 19 RSX components.

### Protected execution

From a clean 1.x checkout with the platform prerequisites installed, use
a fresh output directory for each build. The complete system build
provides the resident and listing inputs required by the utility builders.

```sh
python3 -B tools/build_complete_system.py
python3 -B tools/build_z80pack_image.py --rom-qualification --output build/rom-332
python3 -B tools/test_z80pack_rom_xip.py --image-dir build/rom-332
python3 -B tools/build_z80pack_image.py --output build/rom-692 \
  --format 'Dictaphone 6000 CP/M Rev. A (80T, DS, DD, 692K)'
python3 -B tools/test_z80pack_rom_xip.py --image-dir build/rom-692
```

The focused 332 KiB disk and the full 692 KiB development disk passed
with CPU and DMA writes blocked from DF00h through FFFFh. The test works
on private disk copies and checks the guard, cold boot, transient execution,
CPX reconstruction, ECHO load and unload, and the following PDS profiles.
For each profile Function 182 found TEST and the service returned 5253h
before and after WARM. Unloading TEST restored the original COM limit.

| Profile | HISTORY / MCL / VAR bytes | Helper base | Initial helper SP | Maximum COM bytes |
| --- | --- | --- | --- | ---: |
| Minimum | 0 / 0 / 0 | D1C4h | D5C1h | 54,400 |
| Default | 192 / 0 / 0 | D104h | D501h | 54,272 |
| Maximum | 384 / 128 / 512 | CDC4h | D1C1h | 53,376 |

At the relocation baseline (`14c364fa`), minimum free stack space was
42 bytes for the loader, 8 bytes for the system and 10 bytes for BDOS.
The subsequent [shared query change](Utility%20Version%20Qualification.md#2026-12-14-shared-query-stack-on-1x)
increased the system reserve to **12 bytes on this boot test** and
**10 bytes on the tested help and version paths**. Loader and BDOS
reserves on the boot test stayed unchanged. The eight-byte acceptance
threshold still applies. Repeat the measurements after stack changes.
The test records the ROM binary and disk hashes, profiles and stack measurements
in `rom/rom-xip-qualification.json`. The standalone boot manifest records
only the build stage.

All 11 cpmsim RAM-only binaries and the four RAM-only system-track disks
matched clean builds of `a07af9ae` byte for byte. The complete Model 4 build
also passed. These are engineering checks. Release contents are unchanged.

The 332 KiB disk cannot hold the full development utility set. At the
time of the relocation fix, STAT MEM still used conventional addresses
for some upper-memory rows on ROM. The original tests covered live PDS
sizes and maximum COM values. Review the private selector, worker and
gateway assumptions separately during any future 2.0 integration.

## cpmsim STAT MEM verification — 2026-12-14

The [STAT utility](128%20STAT%20Utility.md) now selects the fixed map
using the running BIOS on the paired 1.x development disks. The upper
map spans D5D0h–FFFFh. The 27 ROM-mode rows cover 15 writable groups,
131 bytes of unused RAM, six packed code components, the initialization
template, cold initializer, three trampolines in one row, boot entry and
448 bytes of unused ROM. The conventional RAM map retains its 11 rows.

The test checks five complete maps per boot. It starts with RCP loaded,
loads TEST.RSX, warm boots with TEST installed, unloads TEST, then
unloads RCP. Each row is checked against an independent expectation for
its owner, endpoints and byte count. The test also checks the PDS owner
sizes and the following whole-record COM limits.

| PDS profile | Initial | With TEST, before and after WARM | After TEST unload | After RCP unload |
| --- | ---: | ---: | ---: | ---: |
| Minimum | 54,400 | 52,864 | 54,400 | 54,400 |
| Default | 54,272 | 52,736 | 54,272 | 54,272 |
| Maximum | 53,376 | 51,840 | 53,376 | 53,376 |

Both RAM and protected ROM boots passed on the 332 KiB and 692 KiB
development disks, for 60 maps in total. The protected execution commands
above now include these checks. Their reports record the STAT and disk
hashes under `stat_maps`. An independent negative test redirected only
the transient's WBOOT reads on disposable media. Both boots rejected the
unknown layout without printing a map.

Compared with `14c364fa`, both boot ROMs, the standalone STAT.COM, all 11
RAM-only system binaries and all four RAM-only system-track disks matched
byte for byte. The paired transient grew from 8,666 to 9,481 bytes. The
RAM-only release profile and 1.x resident code are unchanged.

### System stack investigation

A diagnostic cpmsim trace reached D62Ch on the 32-byte system stack
during the shared command-tail help scan, before STAT switched to its
private stack. That leaves eight bytes. The scanner saved BC and HL to
rescan a failed token. An isolated experiment continued from the first
unmatched byte instead, checking the remaining length before reading.
This saved four stack bytes on the tested normal command paths. The
standalone version-query test peaked at 22 bytes, leaving ten free.

PR #717 subsequently applied this change to the shared parser. The
[query qualification](Utility%20Version%20Qualification.md#2026-12-14-shared-query-stack-on-1x)
covers token matching, register preservation, utility identities and
resident dispatch. The merged boot workload leaves 12 system-stack bytes
free. The measured help and version paths leave 10. The acceptance
threshold remains eight bytes.
