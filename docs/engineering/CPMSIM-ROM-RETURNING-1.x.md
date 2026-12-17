# BetterCP/M (Standard) 1.x protected CP/M 2.2 returning tests

[Phase 4](#current-only-command-lookup-at-boot) reaches **430 of 430**
required cases cumulatively with the opt-in current-only boot setting
on the paired D506h build. The [Phase 3](#dri-xsub-on-the-paired-compatibility-build)
build retains A0 fallback and its **428 of 430** default result.
These results use the default persistent-data configuration.
The [Standard 1.4 follow-up](#standard-14-xsub-and-console-results)
extends original DRI XSUB to all 32 owner configurations on both
paired builds and records six additional console matches.

On 14 December 2026 the [ROM runner](../../tools/run_validation_rom.py)
completed 11 groups on each of the three development images from
[the protected ROM campaign](CPMSIM-ROM-COVERAGE-1.x.md). The 332 KiB
focused disk and both 692 KiB disks gave **273 distinct required passes
per disk set** with zero reported failures or errors. The [controlled disk table checks](#controlled-disk-tables)
and [direct BIOS checks](#direct-bios-setup-and-drive-selection) subsequently
covered nine more requirements. The [track and sector translation campaign](#track-offset-and-sector-translation)
repeated those checks and added two more. The [DMA and transfer checks](#dma-transfers-and-write-types)
brought the total to 287. The [boot checks](#boot-wboot-and-gateway-reconstruction)
reran the earlier groups and brought coverage to 290. The
[BIOS console checks](#bios-console-status-input-and-output) added three
more. The [reader and layering checks](#reader-and-direct-bios-calls)
repeated these cases after the PTR parity fix and brought coverage to
295. The [CCP input checks](#ccp-prompts-and-command-input) brought
coverage to 298. The [command recognition checks](#ccp-command-recognition)
repeated the input checks and brought coverage to 303. The
[drive and transient checks](#ccp-drive-selection-and-transient-entry)
brought coverage to 308. The
[PATH checks](#ccp-drive-and-user-lookup-under-two-path-settings)
brought coverage to 309 under the default policy and 311 when 0493
and 0494 use `PATH $$`. The [termination checks](#partial-loads-and-transient-termination)
brought those totals to 315 and 317. The
[disk limits and drive resource checks](#disk-limits-and-drive-resources)
brought those totals to 321 and 323. The
[controller and operator checks](#controller-retries-and-bad-sector-recovery)
brought those totals to 330 and 332. The
[load rejection and recovery checks](#load-rejection-and-the-next-command)
brought those totals to 335 and 337. The
[resident command checks](#resident-commands-and-dir-visibility)
brought those totals to 340 and 342. The
[ERA, TYPE and recovery checks](#era-type-and-resident-error-recovery)
brought those totals to 343 and 345. The
[restart checks](#ccp-overlay-and-cold-boot)
brought those totals to 345 and 347. The
[device checks](#raw-disk-and-character-devices)
brought those totals to 349 and 351. The
[DRI SUBMIT check](#original-dri-submit-and-xsub)
brought coverage to 350 and 352. The [console character checks](#console-character-input-and-output)
brought those totals to 379 and 381. The
[buffered console checks](#buffered-console-input)
brought those totals to 396 and 398. The
[scrolling and printer checks](#console-scrolling-and-printer-echo)
brought those totals to 404 and 406. The
[manual directory checks](#read-only-files-and-ccp-user-selection)
brought those totals to 407 and 409. The
[character device checks](#reader-punch-list-and-iobyte)
brought those totals to 415 and 417. The
[file and disk protection checks](#file-and-disk-write-protection)
brought those totals to 423 and 425. The
[media replacement checks](#logged-media-replacement)
brought those totals to 424 and 426. The
[direct CCP return checks](#direct-ccp-return-without-wboot) brought
cumulative coverage per disk set to **427 of 430** with the default A0
fallback and **429 of 430** when 0493 and 0494 use `PATH $$`. Release
scope is unchanged.

The [card ledger](evidence/2026-12-14-cpmsim-rom/rom-returning-cards.tsv)
records both geometries. The focused and full 692 KiB ledgers were identical.
Some file observations differ across geometries, including successful
directory slot numbers. Each card's status matched on all three sets.
The [run record](evidence/2026-12-14-cpmsim-rom/rom-returning.json)
retains the constructor and test revisions, boot and simulator identities,
program and transcript hashes, private disk hashes before and after each
session, exit status and stack reserves.

## Returning coverage

| Catalog class | Passed | Observation | Listed but skipped | No row | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Required | 273 | 0 | 95 | 62 | 430 |
| Profile required | 0 | 0 | 11 | 17 | 28 |
| Not guaranteed | 0 | 24 | 0 | 92 | 116 |
| Optional | 0 | 0 | 1 | 2 | 3 |
| Outside scope | 0 | 0 | 8 | 42 | 50 |

The returning groups cover CP/M 2.2 baseline behavior. Only a P row from
the catalog owner counts toward its requirement. FILETEST also lists
0368 and 0369, whose owner is RANDTEST. Each run retains those two
additional skip rows in the raw group results. The 28 profile-dependent
cards retain their suite profile IDs pending separate applicability review.
The historical RAM ledger supplies no passes here.

| Group | Required passes | Required still open |
| --- | ---: | ---: |
| ENTRYTST | 25 | 13 |
| BDOSTEST | 56 | 3 |
| BIOSTEST | 5 | 25 |
| DIRTEST | 49 | 3 |
| FILETEST | 68 | 0 |
| RANDTEST | 39 | 2 |
| DISKTEST | 11 | 6 |
| CCPTEST | 12 | 29 |
| CPUTEST | 2 | 0 |
| ECOTEST | 1 | 4 |
| ERRTEST | 5 | 13 |
| CONSTEST (separate console campaign) | 0 | 59 |

Each group starts a new guarded emulator on disposable disks. The runner
checks the installed COM against the pinned suite and runs the selected
command through the summary, prompt and clean exit. The disk tests share
the [existing fixture preparation](../../tools/run_validation_returning.py).
DISKTEST uses D at the scratch prompt, returns to B and preserves the
completed BTFULL extent. ENTRYTST exercises Function 40 on A. The comparison
allows its deleted ENT40.$$$ entry and the previously erased allocation block
it used. The runner also checks drives outside each group's write scope.

## Stack regression and correction

The original 40-byte BDOS stack fell below the eight-byte reserve required
by [Specification 169](169%20z80pack%20ROM%20Stack%20Capacity%20Qualification.md).
The suite summaries alone did not expose the problem. A diagnostic trace
located the deepest sampled call at the conversion from a sector-size code
to bytes in [the cpmsim mapper](../../src/platform/z80pack/disk.mac).
The stock qualification guard supplied the measurements below.

| BDOS bytes free | 332 KiB before | 332 KiB after | 692 KiB before | 692 KiB after |
| --- | ---: | ---: | ---: | ---: |
| DIRTEST | 6 | 10 | 6 | 10 |
| FILETEST | 4 | 8 | 4 | 8 |
| RANDTEST | 6 | 10 | 6 | 10 |
| DISKTEST | 6 | 10 | 4 | 8 |

At `fe8224cd`, ZP_BYTES transfers directly to the byte-count decoder
for uniform sectors. Mixed sectors use at most one temporary word.
The [decoder regression](../../tools/test_z80pack_slot_size.py) covers 32
positions at four sizes in both paths and checks BC, HL, IX and SP. It
rejected the previous uniform path on the first slot. All three rebuilt
images passed. The change affects ordinary and protected cpmsim builds.
In each 8,448-byte ROM, all 44 changed bytes fall within F01Dh–F04Fh.
Stack reservations, the ROM boundary and COM capacity remain unchanged.

FILETEST and 692 KiB DISKTEST reach the minimum reserve. These results
cover the measured workloads. The mixed-sector check exercises the
assembled routine in isolation. If BetterCP/M Banked adopts the mapper,
recheck its stack use and placement against its own calling conventions.

The integrated protected boot, identity, storage and CONFIG regressions,
the capacity and recovery tests at `9c60504c`, and ordinary RAM boot
passed on all three rebuilt sets. The RAM boot test now recognizes
both prompt spacings and checks the simulator exit status.

## Reproduction

Use the [guest build procedure](CPMSIM-ROM-COVERAGE-1.x.md#reproduction)
with guest revision `fe8224cd` and the matching qualification simulator.
Use a private clone of the independent cpm-compatibility suite at
`a9a878fcd2e36698c7e856654a85847a004fdd20`. The native build uses the
ordinary z80pack simulator and its CP/M 2.2 system disk. The validation
step uses the guarded simulator. Run the last two commands for each image
with a fresh output path.

```sh
python3 -B "$SUITE/tools/build_zsm4_suite.py" --cpmsim "$CPMSIM"
python3 -B tools/test_z80pack_slot_size.py --image-dir "$IMAGE"
python3 -B tools/run_validation_rom.py --image-dir "$IMAGE" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" --output "$OUT"
```

The runner retains the media, boot HEX, Expect scripts, transcripts and
group results under the output directory. It writes cards.tsv and
returning.json only after all groups complete and the inputs still match.

## Controlled disk tables

On 15 December 2026 the [guest probe](../../tests/fixtures/conformance/rom-disk-tables.mac)
and [host verifier](../../tools/run_validation_rom_tables.py) at `abb258d7`
covered seven additional BIOSTEST requirements on each of the same three
protected images. The [run record](evidence/2026-12-15-cpmsim-rom/rom-tables.json)
maps each card to its observations. Each table sample gives HL and the
bytes copied from that address in hexadecimal.

**The first supplement brought coverage to 280 of 430 required cases.** The returning ledger above
keeps its 273 P rows. The combined ledger marks seven former skips as
PASS_CONTROLLED, leaving 88 skips and 62 cases without a row. All 28
profile requirements remain unassessed. The suite's allocation group runs
the safe checks alone. Its full controlled path also attempts to patch
BIOS jumps for disk tracing. The standalone probe calls public BDOS
functions and leaves those vectors alone.

| Cards | Controlled observation |
| --- | --- |
| 0424–0425 | Function 27 followed B, C and B again. C held SEED.DAT across blocks 7, 8 and DSM. The host checked its contents with cpmtools and compared every allocation byte, most significant bit first. |
| 0426 | Empty B matched AL0 and AL1 with every remaining byte clear. |
| 0427 | B gained one block after writing and closing LIVE.DAT. Reopening returned all 128 bytes and then EOF. Deletion freed the block. Both live and freed snapshots preceded drive reselection. |
| 0431–0432 | All 15 Function 31 bytes on B and C matched the configured FDF fields. B and C used the same geometry within each set. The verifier accepts shared or distinct pointers. |
| 0433 | After verifying B's DPB, the guest changed the low byte of OFF from 6 to 7, queried it again, copied the response and restored the original byte before any output or file access. The next query and later reselections returned the original DPB. |

| Disk set | DSM | ALV bytes | Reserved blocks | LIVE.DAT block |
| --- | ---: | ---: | --- | ---: |
| 332 KiB focused | 165 | 21 | 0 | 1 |
| 692 KiB focused | 345 | 44 | 0–4 | 5 |
| 692 KiB development | 345 | 44 | 0–4 | 5 |

The ALV length is (DSM + 8) divided by 8 with the remainder discarded.
Both geometries used a shared ALV at D8D4h and separate DPBs at D7F5h
and D845h. Those addresses describe these runs only. The loader, system
and BDOS stacks retained 44, 20 and 12 bytes respectively.

All source disks stayed byte-identical. Each private A, C and D matched
its pre-run hash. The verifier compared the whole private B against an
erased disk with exactly the deleted directory entry and its data record.
These tests cover the Standard cpmsim ROM profile. Any Banked adoption
needs fresh measurements of its public pointers and stack use.

### Repeat the controlled checks

Use the three image directories, guarded simulator and pinned suite from
the reproduction steps above. Choose a new output directory. The verifier
matches the inputs to the returning record, tests ROM protection, then
assembles and installs TABLES.COM on each private D.

```sh
python3 -B tools/run_validation_rom_tables.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" --output "$OUT"
```

The output includes the private disks, listings, transcripts, a 627-row
cards.tsv with separate returning and combined results, and rom-tables.json.
The checked-in record includes the combined ledger hash. Simulator timing
can change transcript hashes between runs.

## Direct BIOS setup and drive selection

On 15 December 2026 the [direct BIOS probe](../../tests/fixtures/conformance/rom-bios-setup.mac)
and [verifier](../../tools/rom_bios_setup.py) at `eaf88d63` passed 0449 and
0450 on the 332 KiB focused, 692 KiB focused and 692 KiB development sets.
The [combined run record](evidence/2026-12-15-cpmsim-rom/rom-bios.json)
includes a fresh run of the seven table checks. Only 0449 and 0450
changed in the 627-card ledger. The 273 returning passes and nine
controlled passes leave **148 required cases open**, comprising 86 skips
and 62 without rows. The 28 profile requirements remain unassessed.

**0449.** Each session called the public BIOS via the page-zero WBOOT
pointer. The guest varied the drive, track, sector and DMA address one at
a time. Five initial reads checked independently seeded records on B and C.
Each of five ordinary writes was followed by a read with no intervening
setup. The guest checked the entire 128-byte pattern, the other DMA buffer
and the surrounding guard bytes. It buffered the trace until all calls
finished, then printed it after restoring A and DMA 0080h.

The host compared both private scratch images byte for byte against the
expected records in FDF sector order. The fifth write replaced the fourth
at B track 9 record 1 after changing only DMA. The intervening read
verified the fourth pattern. Private A and D and all source media remained
unchanged. Stack reserves were 44 bytes for the loader, 20 for the system
and 12 for BDOS in all six sessions.

**0450.** SELDSK returned four distinct headers for A–D. Every configured
selection yielded a DPB matching all 15 geometry bytes. Repeated selections
returned the same header for the selected drive. All E–P selections
returned zero. The verifier assumes no fixed header addresses.

The pinned cpmsim controller rejects command 2 at port 13 before opening
media and retains status 7 at port 14. Before each call the guest set a
known physical drive, track FEh and that status marker. All 30 selection
and setup calls left the three values unchanged. All 15 transfers returned
success with status zero and the expected physical drive and track.
These are controller samples at call boundaries. They establish deferred
I/O for this adapter and cannot count individual commands within a call.
No protected vector or simulator change was needed.

### Repeat the direct BIOS checks

Append `--bios` to the [controlled checks command](#repeat-the-controlled-checks)
with a fresh output directory. The runner installs SETUP.COM on a separate
private D for each BIOS session. It writes rom-bios.json and cards.tsv
after all six sessions pass. Without the option it retains the seven-case
behavior.

In the run record, each BIOS transfer lists direction, drive, decimal track
and record, hexadecimal DMA address and first data byte. Each eight-byte
sample contains the BIOS vector offset, a little-endian argument word
(data seed for transfers), controller status, physical drive, physical
track and little-endian SELDSK result (zero for other calls).

## Track offset and sector translation

On 15 December 2026 the [positioning tests](../../tools/run_validation_rom_translation.py)
at `fa35b280` passed 0453 and 0454 on all three rebuilt sets. The
[run record](evidence/2026-12-15-cpmsim-rom/rom-translation.json) covers
the corrected guest. Each returning ledger matched its earlier SHA-256
after all 11 groups ran again. All nine prior controlled cases passed.
The combined ledger has 273 returning and 11 controlled passes, 84 skips
and 62 required cases without rows. All 28 profile requirements remain open.

### Shared BDOS correction

The original [BDOS positioning routine](../../src/bdos/unified.mac)
always passed DE=0 to SECTRAN. On each original ROM, the guest read
the identity fixture on B and failed on the translated fixture on C.
The instruction trace showed the first translated record reaching
SECTRAN with BC=0 and DE=0 despite a nonzero XLT pointer. SETSEC
received 0 where the fixture required 5.

UB_POSITION now reads the first word of the selected drive's disk
parameter header (DPH) into DE for SECTRAN. The track counter starts at
the reserved-track count (OFF), then advances once per full track. This
frees enough bytes for the pointer lookup. A null table still selects
identity translation. No shipped disk format or physical sector map changed.

The assembled BDOS remains 3,447 bytes. In each 8,448-byte ROM only the
24 bytes at EB9Dh–EBB4h changed. The [relocation inventory](159%20ROM-RAM%20Ownership%20Inventory.md)
accounts for one additional reference to the existing live DPH pointer.
The 448-byte ROM reserve and stack reservations are unchanged.
BetterCP/M Banked should check visibility of both the DPH and the table
it references across the BDOS and BIOS call boundary before adopting this fix.

### Evidence for 0453 and 0454

The instruction model executed the rebuilt protected ROM's positioning
routine and BIOS vectors. It checked each allocatable record twice,
once with a null table and once with an XLT that rotates the 36 logical
records by five positions. For every record it checked the order of
SETTRK, SECTRAN and SETSEC, track BC including OFF=6, zero-based BC
and table DE at SECTRAN, and translated HL copied into BC at SETSEC.
The model also verified the final BIOS track and sector words and a
balanced stack. An isolated OFF=255 check crossed from track 255 to 256
without attempting a physical transfer.

| Set | Last relative record | Last track | Position traces |
| --- | ---: | ---: | ---: |
| 332 KiB focused | 2,655 | 79 | 5,312 |
| 692 KiB focused | 5,535 | 159 | 11,072 |
| 692 KiB development | 5,535 | 159 | 11,072 |

Boundary rows give the relative record, track, logical record within the
track, XLT pointer and translated sector in decimal. The trace includes
the transition from record 143 to 144, where the test file crosses from
track 9 to 10.

The [live guest](../../tests/fixtures/conformance/rom-translation.mac)
opened POSITION.DAT through BDOS on private B and C, checked 64 records
of 128 bytes per drive and required EOF. Both files span blocks 8, 9, 10
and the last legal block. The host placed C's directory and data using the
rotation before applying physical sector skew. The guest temporarily
installed the table in C's RAM DPH, restored the original null pointer
and queried it again. All four private disk hashes stayed unchanged.
Loader, system and BDOS stack reserves were 44, 20 and 12 bytes.

The protected execution, identity and ordinary RAM boot regressions
passed on all three sets. The shared BDOS instruction tests include the
page-zero WBOOT jump required for error recovery. The separate Model 4
operator-recovery run aborted in trs80gp before capture and provides no
new Model 4 runtime result.

### Repeat the translation campaign

Build all three sets from `fa35b280` using the [development build procedure](CPMSIM-ROM-COVERAGE-1.x.md#reproduction).
Run the protected execution test for each set first. Use the pinned suite
and simulator from the [returning campaign](#reproduction) and a new output
directory. The earlier seven- and nine-case commands remain bound to their
original images.

```sh
for IMAGE in "$FOCUSED_332" "$FOCUSED_692" "$DEVELOPMENT_692"; do
  python3 -B tools/test_z80pack_rom_xip.py --image-dir "$IMAGE" \
    --simulator "$GUARD/z80pack/cpmsim/cpmsim" || exit 1
done
python3 -B tools/run_validation_rom_translation.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" --output "$OUT"
```

## DMA, transfers and WRITE types

On 15 December 2026 the [guest probe](../../tests/fixtures/conformance/rom-transfers.mac)
and [host verifier](../../tools/run_validation_rom_transfers.py) at
`30f65965` passed 0456–0458 on the three protected images from the
translation campaign. The [run record](evidence/2026-12-15-cpmsim-rom/rom-transfers.json)
adds three controlled results. The repeated 33 returning groups and
11 earlier controlled checks reproduced the prior ledger exactly.
The 273 returning passes and 14 controlled passes leave **143 required
cases open**, including 81 skips and 62 without rows. The 28 profile
requirements remain unassessed.

Each image ran twice on private disks, once on the pinned qualification
simulator and once on a separate build with a [read-only observer](../../tools/cpmsim_bios_trace.h).
The observer samples registers and memory at BIOS entry and the matching
return. The ROM and public jump table stay intact. Both simulators passed
the protection checks. For each pair the probe, initial and final disk
hashes and stack margins matched. The loader, system and BDOS retained
44, 20 and 12 bytes respectively.

| Card | Observed behavior |
| --- | --- |
| 0456 | BDOS alternated application buffers 4001h and 4183h with the directory buffer D9FDh from B's DPH. The guest checked all 128 data bytes and the surrounding memory, including the inactive buffer. |
| 0457 | Direct BIOS reads and writes on C used one SETDMA. An empty backing file forced read status 05h. A read-only image forced write status 06h. Both matched controller status. Restoring access gave a successful read of the original data, a write and a readback. |
| 0458 | On B the first data write to a new block used C=2. The next record and an overwrite after reopening used C=0. Directory writes during creation, allocation and closing used C=1. |

The host checked both complete scratch images, compared C immediately
before and after the failed write, and extracted B's two-record file
with cpmtools. It also verified A and D were unchanged. With either fault
omitted, the probe failed on all three images.

The trace covers SETDMA, READ and WRITE during the marked operations.
The 332 KiB set recorded 69 calls and each 692 KiB set recorded 197.
The larger directory required 64 additional SETDMA and READ pairs.
In the record, application rows give phase, operation and hexadecimal
DMA address. Write rows give phase, track, record, hexadecimal DMA
address and C. The observed addresses describe this Standard ROM layout.
A Banked port would need to identify the active memory bank as well.

### Repeat the transfer checks

Use the three image directories and pinned suite from the translation
campaign. Keep the original qualification build's environment.json and
z80pack source directory with its executable. Run as an unprivileged user
on a filesystem that enforces Unix write permissions. The verifier builds
the observer in the new output directory and changes permissions only on
its own copy of C at the guest's input prompts.

```sh
python3 -B tools/run_validation_rom_transfers.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" --output "$OUT"
```

The runner checks the preceding ledger hash before adding the three cases.
The output retains the private disks, transcripts, raw BIOS traces,
combined cards.tsv and rom-transfers.json.

## BOOT, WBOOT and gateway reconstruction

On 15 December 2026 the [boot runner](../../tools/run_validation_rom_boot.py)
at `203955e5` verified 0464–0466 on the 332 KiB focused, 692 KiB focused
and 692 KiB development sets. The [run record](evidence/2026-12-15-cpmsim-rom/rom-boot-contracts.json)
includes the three rebuilt image identities, continuation records, CCP
handoffs, disk hashes and trace hashes. The runner repeated all 11 returning
groups and 14 earlier controlled cases per set on the new guest bytes.
The combined ledger has **290 of 430 required passes** per set, comprising
273 returning and 17 controlled passes. The remaining 140 include 78 skips
and 62 cases without rows. The 28 profile requirements remain unassessed.

### Why the first CCP instruction matters

On the previous 332 KiB image, all three BIOSTEST selectors printed P.
The [instruction observer](../../tools/cpmsim_boot_trace.h) caught a defect
before the CCP could mask it. BOOT from B reached the CCP with the BDOS
drive set to A, C still holding function number 0Eh and 0004h still holding
01h. The A prompt alone could not establish the register contract.

The [shared Standard gateway](../../src/system/gateway.mac) at `af013a7b`
publishes the saved drive at 0004h and in C after Function 13. Drive A
bypasses Function 14. For other drives UB_SELECT leaves the selected
drive in C. The CCP still packs the user nibble on transient entry.
The gateway fits its original allocation and preserves the system stack.
The [ROM inventory](159%20ROM-RAM%20Ownership%20Inventory.md) accounts
for the two absolute operands removed by relative branches. Any Banked
integration should check its own CCP entry and page-zero handling.

### Observed public state

Each run installed the pinned BIOSTEST.COM on an empty private B disk.
The runner invoked each selector twice, first to save BTBOOT.DAT and
transfer control, then to verify the result. It checked the entire B
image after each step, including the saved drive, pending selector,
pass bits and gateway operands. A, C, D and all source disks stayed
unchanged. The ordinary qualification build and the observed build
agreed on disk contents, records and stack margins. The loader, system
and BDOS retained 44, 20 and 12 bytes respectively in these sessions.

| Case | Transfer from B | Evidence before CCP execution |
| --- | --- | --- |
| 0465 | Programmed WBOOT | C, BDOS drive and 0004h all held 01h. The prompt and next BIOSTEST launch were on B. |
| 0466 | WBOOT through the saved operand | At WBOOT both JMP opcodes were 00h with operands intact. Both were C3h at CCP entry and at the next transient entry. |
| 0464 | Programmed BOOT | C, BDOS drive and 0004h all held 00h, as at initial cold start. The runner required the A prompt before switching back to B to verify. |

The observer followed the live CCP descriptor through JP (HL). At each
handoff DMA was 0080h and IOBYTE was 95h. For these images 0000h jumped
to F1ACh and 0005h jumped to the live TPA boundary at D501h, which
jumped to BDOS at DF9Eh. These addresses describe the tested configuration.
No BIOS vector or ROM byte was patched.

### Repeat the boot checks

Build all three sets at `203955e5` using the
[development procedure](CPMSIM-ROM-COVERAGE-1.x.md#reproduction).
Use the [pinned suite and simulator](#reproduction), the original
qualification sources and environment.json, and a fresh output directory
on a filesystem that enforces Unix write permissions. The runner repeats
the earlier disk and DMA tests before launching the boot selectors.

```sh
for IMAGE in "$FOCUSED_332" "$FOCUSED_692" "$DEVELOPMENT_692"; do
  python3 -B tools/test_z80pack_rom_xip.py --image-dir "$IMAGE" \
    --simulator "$GUARD/z80pack/cpmsim/cpmsim" || exit 1
done
python3 -B tools/run_validation_rom_boot.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" --output "$OUT"
```

## BIOS console status, input and output

On 15 December 2026 the [console runner](../../tools/run_validation_rom_console.py)
at `40a0136d` passed 0468–0470 on each of the three protected disk sets.
The [run record](evidence/2026-12-15-cpmsim-rom/rom-console.json) extends
the boot campaign on the same ROM and disk images. The runner verified
the preceding ledger and added three controlled passes. It left the
original returning results intact. The 273 returning and 20 controlled
passes leave **137 required cases open** (75 skips and 62 without rows).
The 28 profile requirements remain unassessed.

The pinned BIOSTEST character group temporarily replaces BIOS output
entries with counting stubs. On protected ROM the [CHARIO probe](../../tests/fixtures/conformance/rom-console.mac)
instead derives the real BIOS vectors from the WBOOT operand at 0001h.
A [read-only observer](../../tools/cpmsim_console_trace.h) in a second
guarded simulator records the entry registers, port traffic and matching
returns. The probe marks only its direct calls so BDOS prompts stay out
of the trace. The original simulator and the observed build agreed on
terminal bytes, printer contents, disk hashes and stack margins. After
probe installation all four private disks remained unchanged. The
loader, system and BDOS retained 44, 20 and 12 stack bytes respectively.

- **0468 — CONST.** The initial empty call returned 00h. With one K
  queued, two consecutive polls returned FFh without reading the data
  port. CONIN returned that K. The following poll returned 00h.
- **0469 — CONIN.** The host delayed control-P and a high-bit K until
  after their respective prompts. Both reads polled an empty status
  port before receiving data. The observer saw 10h and CBh at the input
  port and 10h and 4Bh in A on return. The terminal recorded no echo.
- **0470 — CONOUT, LIST and PUNCH.** The observer compared C at each
  logical entry with the byte sent to the selected port. The runner
  separately compared the literal terminal stream and printer file.

| Vector | IOBYTE | Destination | Bytes in order |
| --- | --- | --- | --- |
| CONOUT | 95h | Terminal, port 1 | 4Fh 07h 09h (O, bell, literal tab) |
| LIST | 95h | Printer, port 3 | 4Ch 0Ch (L, form feed) |
| PUNCH | 85h | TTY, port 1 | 50h 1Bh (P, escape) |
| LIST | 55h | CRT, port 1 | 4Ch 0Ch (L, form feed) |

The probe selected PUN:TTY to keep output on its own terminal because
cpmsim shares its auxiliary pipe across instances. This verifies the
logical PUNCH call. Delivery to an external auxiliary receiver remains
unassessed. The final status call verified restoration of IOBYTE 95h.

### Repeat the console checks

Use the [boot campaign images and execution receipts](#repeat-the-boot-checks),
the same pinned suite and qualification simulator, its source tree and
environment.json, and a new output directory. The runner saves the private
media, transcripts, printer files, console traces, combined cards.tsv and
rom-console.json. The number of empty polls depends on host scheduling.

```sh
python3 -B tools/run_validation_rom_console.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" --output "$OUT"
```

## READER and direct BIOS calls

On 15 December 2026 the [LAYERS runner](../../tools/run_validation_rom_layers.py)
at `b1f7f153` verified 0471 and 0473 on rebuilt 332 KiB focused, 692 KiB
focused and 692 KiB development images. The [run record](evidence/2026-12-15-cpmsim-rom/rom-layers.json)
identifies the corrected ROMs, boot and console replays, simulator builds,
traces and private media. All 11 returning groups and 20 earlier controlled
cases ran again on each set. Only 0471 and 0473 changed in the 627-entry
ledger. The 273 returning and 22 controlled passes leave **135 required
cases open**, comprising 73 skips and 62 cases without rows. The 28
profile requirements remain unassessed, including BIOS-LIST case 0472.

### Reader parity and EOF

The previous cpmsim PTR input path returned port 5 unchanged. It passed
the ordinary R check but returned D2h for a high-bit R. The
[cpmsim BIOS change](../../src/platform/z80pack/chario.inc) at `308ee150`
clears bit 7 after the read. Rotating the LIST selector left twice
extracts the same two IOBYTE bits as rotating right six times. This
recovered space for the mask and two padding bytes, preserving the
offsets from IO_AUXOT onward. The ROM still has 448 spare bytes.
The runner exercises the assembled LIST vector with L and form feed
across all 256 IOBYTE values, checking each output port or silent route.
Review the PTR mask when integrating ports that share this adapter with
BetterCP/M Banked.

The [guest probe](../../tests/fixtures/conformance/rom-layers.mac) used
the real page-zero WBOOT operand to find the BIOS. Both the qualification
simulator and the [observed build](../../tools/cpmsim_layers_trace.h)
read 52h and D2h through RDR:TTY and returned 52h for each. With IOBYTE
99h and 9Dh the two unassigned readers returned 1Ah without a data
port read.

The observed build also ran `D:LAYERS PTR`. The runner redirected the
three references to the shared auxiliary input FIFO in a private copy of
cpmsim to a per-session FIFO. The port handler and EOF logic stayed
intact. The host queued 00h through FFh and closed the writer. The trace
matched all 256 raw bytes to their seven-bit results in A. A further call
returned 1Ah from the empty pipe. This extra test exposed the failure on
the earlier protected image. The stock simulator never received test data
through the shared pipe.

### BIOS and BDOS comparison

- **Tab handling.** After a carriage return and A, direct CONOUT emitted
  one literal tab. BDOS Function 2 still saw column one and emitted seven
  spaces to reach column eight.
- **Pending input.** BDOS output lookahead buffered Q. Function 11
  reported ready while BIOS CONST reported empty. Direct CONIN read
  control-P without echo and left Q pending. Function 1 retrieved and
  echoed Q.
- **Cooked input.** Function 1 consumed two control-P toggles and echoed
  only Z. Neither session wrote a printer file.
- **DMA.** The probe checked all 128 bytes of both the default and alternate
  buffers. The observer checked that BDOS DMA stayed at 4000h during the
  BIOS calls and rejected any SETDMA call in the measured interval.

All four private disks remained unchanged after probe installation. Both
simulator builds retained loader, system and BDOS stack margins of 44, 20
and 12 bytes respectively. The same guest probe also passed on each
conventional RAM boot with the private reader. The coverage totals count
each required case once.

### Repeat the reader and layering checks

Build all three sets at `b1f7f153` and follow the
[boot procedure](#repeat-the-boot-checks) on those new images. Set
`BOOT_RECORD` to the resulting rom-boot-contracts.json. Use a new output
directory for the following command. It runs the previous console checks
on the same inputs and verifies the combined ledger before adding the
two new cases.

```sh
python3 -B tools/run_validation_rom_layers.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --boot-record "$BOOT_RECORD" --output "$OUT"
```

## CCP prompts and command input

On 15 December 2026 the [CCP runner](../../tools/run_validation_rom_ccp.py)
at `0ba99c53` added three controlled passes on each of the same protected
images built at `b1f7f153`. It verified the previous input hashes and
reconstructed the reader campaign ledger before adding the new results.
It carried forward the earlier 295 passes without rerunning them. The
[combined record](evidence/2026-12-15-cpmsim-rom/rom-ccp-input.json)
counts 273 returning passes and 25 controlled passes. Of the 132 required
cases still open per set, 70 were skipped and 62 have no captured row.

Each sequence ran on the qualification simulator and again with a
[private observer](../../tools/cpmsim_ccp_trace.h). Both builds passed
the ROM guard checks. The observer reads the current CCP base at runtime
and uses offsets from the matching assembly listing. It records the BDOS
drive and user at line acquisition, the accepted keys, the counted text at
editor completion and dispatch, and the command paths taken.

- **0475.** The prompt followed the default drive from A to D, B, C,
  back to B and finally A. At `D0>`, an unqualified
  [WHERE](../../tests/fixtures/conformance/rom-where.mac) on D reported
  `<DEFAULT D0>` using BDOS Functions 25 and 32. An unqualified `DIR`
  on B and C listed only the corresponding BONLY.DAT or CONLY.DAT.
- **0477.** The host sent `DIX`, Backspace and `R`, then waited 100 ms
  after the editor displayed `DIR` before sending Enter. The trace showed
  the carriage return before editor completion. Both counted buffers
  held exactly the three bytes of `DIR`, and the listing showed BONLY.DAT.
  [Specification 107](107%20CCP%20Command-Line%20Editor.md) gives Standard
  its own CCP editor. This checks buffered command behavior. Applications
  retain the separate BDOS Function 10 interface.
- **0479.** Enter alone, one space and two spaces reached dispatch with
  counts of zero, one and two respectively. Each returned to the prompt
  before verb lookup, without a diagnostic. A fresh `DIR` after each
  blank line succeeded on B.

All four private disks in each run retained their post-installation
hashes. Loader, system and BDOS stacks had 44, 20 and 12 bytes free
respectively. The same console sequence passed on all three conventional
RAM boots. The instruction traces cover protected execution only. Prompt
styling and the DRI-CCP capacity profile remain separate.

### Repeat the CCP input checks

Use the images and qualification simulator from the
[reader campaign](#repeat-the-reader-and-layering-checks). Keep the
simulator source tree for the observer build. Set `CCP_LISTING` to
`build/ccp/ccp.lst` from that image build. Use the pinned suite checkout
and a new output directory. The runner reads the committed reader record.

```sh
python3 -B tools/run_validation_rom_ccp.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --ccp-listing "$CCP_LISTING" --output "$OUT"
```

## CCP command recognition

On 15 December 2026 the [CCP runner](../../tools/run_validation_rom_ccp.py)
at `31e011fc` repeated 0475, 0477 and 0479 and added 0480–0484 on each
protected image built at `b1f7f153`. The
[command record](evidence/2026-12-15-cpmsim-rom/rom-ccp-commands.json)
carries forward the 295 reader campaign passes. The combined ledger has
273 returning and 30 controlled passes. Of the remaining 127 required
cases, 65 were skipped and 62 have no captured row.

The qualification simulator and the [observer](../../tools/cpmsim_ccp_trace.h)
both passed the ROM guard checks. On each set they ran the original
input sequence and a separate command sequence with private media.
The observer records the counted bytes again at `V_COMMAND`, after
case conversion. It distinguishes entry to the core SAVE handler,
a CPX returning with carry set, and a transient load attempt.
[Marker programs](../../tests/fixtures/conformance/ccpmark.mac)
report their own identity, drive, user and counted tail.

- **0480.** A literal 09h before `DIR` and between `NAME` and `MIXED`
  produced `?` and a usable B0 prompt. The observer saw 09h at dispatch
  even though the editor expanded it on screen. With 20h between the
  tokens the NAME marker ran and reported `TAIL[ MIXED]`.
- **0481.** Lowercase `dir` listed the private B disk. The CCP received
  `nAmE mIxEd aZz-09` and presented `NAME MIXED AZZ-09` to the command
  recognizer. NAME reported `TAIL[ MIXED AZZ-09]` on B, user zero.
- **0482.** With six same-name COM files present, DIR, ERA, REN, TYPE
  and USER were handled by a CPX. SAVE reached the core handler. ERA and
  REN named nonexistent files. SAVE used an invalid page count to
  avoid writing to disk. These checks cover recognition of the six standard
  names. Standard also supports additional commands.
- **0483.** DI and DIRX executed distinct markers. DIRECTORY produced
  `?` and returned to the prompt.
- **0484.** None of the six unqualified commands ran its marker.
  Each corresponding `B:` command ran the expected marker, confirming
  that all six COM files were usable.

Disk hashes stayed unchanged after fixture installation. Loader, system
and BDOS stack margins remained 44, 20 and 12 bytes. The same command
sequence passed on all three conventional RAM boots.

A separate comparison on all six boots found that a leading SPACE
before `DIR`, `DIR ONE.TXT` or `NAME MIXED` produced `?`. DRI's parser
skips leading spaces. The commands worked without the leading space,
and `NAME  MIXED` preserved both separator spaces. Keep this difference
open for parser review. The 0480 result covers TAB rejection and the
SPACE separator control.

### Resident ERA and TYPE on an empty selection

A fresh `ERA MISSING.TXT` could print `NO FILE` twice. The trace showed
two BDOS Search First calls and no delete. The
[assembled DIR path](../../tools/system_layout.py) advances to `RD_NEXT`
after reporting an empty directory. [ERA](../../src/cpx/era-resident.inc)
and [TYPE](../../src/cpx/type-select.inc) entered that same path after
finishing their own searches. A previous DIR could leave its iterator
exhausted and hide the defect.

Commit `fac51234` routes those exits through the
[existing REN return path](../../src/cpx/ren-select.inc), which prints
once and restores the caller's drive and user. Only three jump operands
changed. The payload remains 8,195 bytes with 744 relocations and an
8,448-byte allocation. Review this shared RCP correction when integrating
Standard changes into BetterCP/M Banked.

Before the change, each command searched B3 and C5 twice. The
[relocation test](../../tools/test_rcp_shared_selector.py) now verifies
a single search per selected directory and caller restoration at 4000h,
8101h and A000h. DIR still reports once per empty directory. The
[selector record](evidence/2026-12-15-cpmsim-rom/rcp-empty-selection.json)
identifies the corrected RCP.CPX. The resident ERA and TYPE media tests
also passed on cpmsim.

### Repeat the command checks

Follow the [CCP input procedure](#repeat-the-ccp-input-checks) with
`--commands` and a fresh output directory. The resulting
`rom-ccp-commands.json` identifies the original images and module media.
For the separate RCP regression, build at `fac51234` and run

```sh
python3 -B tools/build_rcp_cpx.py
python3 -B tools/test_rcp_shared_selector.py --report "$SELECTOR_OUT"
python3 -B tools/test_resident_type.py
```

For the corrected-module comparison, use private copies of each set's
input and command disks. On each A disk replace user zero's RCP.CPX
with the rebuilt module and verify its readback. Repeat the two console
sequences on protected and conventional boots. In a third fresh session
on the command disks, select B and run

```text
ERA MISSING.TXT
TYPE MISSING.TXT
ERA [B3,C5]:MISSING.TXT
TYPE [B3,C5]:MISSING.TXT
DIR [B3,C5]:MISSING.TXT
DIR ONE.TXT
```

Each of the first four commands printed one `NO FILE`. The fifth printed
two and the last listed ONE.TXT on B0. All 18 sessions passed with
unchanged disks after setup. These comparisons add no ledger rows.

## CCP drive selection and transient entry

On 15 December 2026 the [lookup runner](../../tools/run_validation_rom_lookup.py)
at `3c7f9587` added five controlled passes on each disk set. It verified
the command campaign ledger and carried forward its 303 passes. The
[combined record](evidence/2026-12-15-cpmsim-rom/rom-ccp-lookup.json)
has 273 returning and 35 controlled passes. Among the 122 open required
cases, 60 were skipped and 62 have no captured row.

The runner used the same protected ROMs and replaced RCP.CPX on each
private A disk with the [corrected module](#resident-era-and-type-on-an-empty-selection).
The qualification simulator and [observer](../../tools/cpmsim_lookup_trace.h)
passed the guard checks. Both ran the same commands as the conventional
RAM boots. None of the nine sessions changed a disk after setup.
Protected loader, system and BDOS stack margins were 44, 20 and 12
bytes respectively.

- **0485.** The prompt and BDOS drive followed A, B, C, B and A at user
  zero. Bare NAME ran distinct B and C markers as the current drive changed.
- **0486.** From A, `B:CCPTEST /0002` ran the pinned test on B and returned
  to A. From B, `C:DIR` bypassed resident DIR and ran the C marker.
  `C:NAME` also ran on C. Both reported drive C via BDOS and returned
  to B. `C:CCPTEST` failed after a single C lookup despite the copy on B.
- **0487.** NAME opened NAME.COM. Both `NAME.COM` and `NAME.TXT` produced
  `?` before reaching the Open call.
- **0488.** A CPX handled `DIR ONE.TXT` without invoking the transient
  preparation routine. Both qualified and local `CCPTEST /0002` reported
  successful entry. At 0100h for `NAME c:one.txt two.dat`, DMA was
  0080h. The FCBs at 005Ch and 006Ch named C:ONE.TXT and default-drive
  TWO.DAT. The counted tail contained an initial space followed by
  `C:ONE.TXT TWO.DAT` and a zero outside the count.
- **0489.** Malformed `B::NAME`, missing `C:NOEXIST` and missing
  unqualified `NOEXIST` returned to a usable B prompt. The last search
  tried B and then A0 under the [default PATH](Numeric-PATH-1.1.md).
  This verifies recovery. Default lookup policy remains a separate
  question for 0493 and 0494.

### Distinguishing transient entry from recovery

0488 covers the state exposed to a running transient. Standard
[builds the FCBs and tail](FULL-TPA-COM-LOADING.md) after Open while
the CCP still owns its command buffer. The protected reader can then
overwrite the CCP. Only successful EOF takes the gateway's jump to the
transient. This differs in internal timing from the DRI sequence.

A 65,536-byte C:BIG.COM began with an executable marker. From B,
`C:BIG one two` produced `FILE WILL NOT FIT`. The reader returned FFh
and the gateway took the jump to 0000h. WBOOT also uses 0100h, so the
observer checked the first 16 bytes there against the ROM reloader.
No BIG marker ran. The B marker succeeded on the next command.

The [CCP tests](../../tools/test_ccp.py) and
[loader tests](../../tools/test_ccp_load_results.py) at `a03f3700`
also passed. These fixtures now use the folded command tail, perform
the prompt snapshot before invoking the loader and read the status
address from the assembled listing. The loader tests cover EOF, two
error returns and overflow under both local and fallback lookup.
The comment correction left the assembled CCP and relocatable module
byte-identical.

### Repeat the drive and transient checks

Use the [CCP input build](#repeat-the-ccp-input-checks) and its
conventional disk sets. Use the pinned suite with its tracked
`suite/build/CCPTEST.COM`. Build the corrected RCP in a separate
Standard checkout at `a03f3700` and set `RCP` to its `build/cpx/RCP.CPX`.
The runner compares the module with the selector record and the CCP
offsets with the previous campaign. Use a fresh output directory.

```sh
python3 -B tools/run_validation_rom_lookup.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --ccp-listing "$CCP_LISTING" --rcp "$RCP" --output "$OUT"
```


## CCP drive and user lookup under two PATH settings

On 15 December 2026 the [PATH runner](../../tools/run_validation_rom_path.py)
at `6d9a7cb1` compared the [default search](Numeric-PATH-1.1.md) with
current-only lookup. The [result record](evidence/2026-12-15-cpmsim-rom/rom-ccp-path.json)
includes both ledger hashes. Each ledger carries forward the 308 earlier
passes after reproducing the previous ledger and checking its hash.
Only the three cases below were added to this comparison.

| Required case | Default current DU then A0 | Current DU only (`PATH $$`) |
| --- | --- | --- |
| 0493, single-drive lookup | B0 found ONLYA on A0 | B0 missed ONLYA and ran ONLYB |
| 0494, current-user lookup | A1 found ONLYA on A0 | A1 missed ONLYA and B1 missed B0's ONLYB |
| 0495, explicit drive | Passed | Passed |
| Cumulative required passes | 309/430 (121 open) | 311/430 (119 open) |

The default ledger retains the original `-` for 0493 and 0494. The
observed A0 fallback is intentional. Those results receive no credit
for strict isolation. The combined ledger credits these two rows only
under current-only lookup. Neither count represents a full rerun under
one setting.

The pinned `CCPTEST /0002` ran locally on B0 and as `B:CCPTEST /0002`
from A0. Distinct NAME programs on B and C identified the selected
drive and user at entry for users 0, 1 and 15. From B, `C:NAME` ran the
matching C program and restored the original B prompt. Qualified misses
stopped after one Open. The next unqualified NAME ran on B. After
`PATH /DEFAULT`, ONLYA again ran from A0 while reporting B0 at entry.

The [observer](../../tools/cpmsim_lookup_trace.h) recorded the live PATH
count and entries at each prompt, the BDOS drive and user at each Open,
the FCB and the transient entry state. The default count was zero.
Current-only encoded one pair, drive 00h and user FFh. Stock protected,
observed protected and conventional RAM boots ran the same 74 commands
on each disk pair. All nine sessions preserved their disks after setup.
Protected loader, system and BDOS stack margins were 44, 12 and 12 bytes.
The earlier 0485–0489 runner also reproduced its ledger on its original
fixtures.

### Layout-specific PATH utility

The full development ROM disk had carried the conventional PATH.COM.
Its WBOOT check correctly refused the protected layout. The focused
disks previously omitted PATH.COM. The
[development image builder](../../tools/build_z80pack_image.py) at
`7beae2c8` now installs the matching build on each disk. The
[PATH builder](../../tools/build_path.py) checks the ROM link records
against the [writable regions](../../metadata/rom-profile-ram-z80pack.tsv)
before assembling the protected copy from the shared source.

| Layout | WBOOT | Numeric PATH | BM1 descriptor |
| --- | --- | --- | --- |
| Conventional RAM | E994h | E432h | D650h |
| Protected ROM | F1ACh | D690h | D650h |

Only the WBOOT operand and four PATH operands differed between the
utilities. The conventional utility and all three ROM boot binaries
remained byte-identical to the previous builds. Each session placed
the other layout's utility on a private D disk. `D:PATH $$` reported
a system mismatch and left the default search intact. Release media
and the default search policy are unchanged.

### Repeat the PATH checks

Build fresh paired disks from `7beae2c8` using the
[three development inventories](CPMSIM-ROM-COVERAGE-1.x.md#reproduction).
Use the same qualification simulator and pinned suite as the drive and
transient checks. Keep the simulator sources for the observer. Set
`BUILD` to the complete system build directory and `OUT` to a new path.
The runner verifies the protected execution receipt for each disk.

```sh
for IMAGE in "$FOCUSED_332" "$FOCUSED_692" "$DEVELOPMENT_692"
do
  for TEST in test_z80pack_rom_xip test_z80pack_rom_identity test_z80pack_boot
  do
    python3 -B "tools/$TEST.py" --image-dir "$IMAGE" \
      --simulator "$GUARD/z80pack/cpmsim/cpmsim" || exit 1
  done
done
python3 -B tools/run_validation_rom_path.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --ccp-listing "$BUILD/ccp/ccp.lst" --rcp "$BUILD/cpx/RCP.CPX" \
  --path-com "$BUILD/utilities/PATH.COM" --output "$OUT"
```

## Partial loads and transient termination

On 15 December 2026 the [exit runner](../../tools/run_validation_rom_exit.py)
at `e48b6fea` added 0025, 0026, 0028, 0501, 0504 and 0595 to both
[ledgers](evidence/2026-12-15-cpmsim-rom/rom-ccp-exit.json). It verified
the previous ledger hashes and repeated the same probes under the default
search policy and `PATH $$`. The remaining required counts are 115 with
the default policy and 113 when 0493 and 0494 use current-only lookup.

Each of the three disk pairs ran 52 commands on stock protected,
observed protected and conventional RAM boots. Every probe was followed
by `CCPTEST /0002` on B0. All nine sessions returned the expected output
and preserved all disks after preparation. Protected loader, system and
BDOS stack margins were 44, 12 and 12 bytes. The
[instruction observer](../../tools/cpmsim_exit_trace.h) ran only on
protected boots. RAM results cover console behavior and disk identity.

### Failed load after one block

For 0501 the private C and D disks each held SHORT.COM with the same
2,048-byte first block. Only D claimed a seventeenth 128-byte record
without an allocation for it. A shorter file ending at ordinary EOF
would have been a successful load. The C copy printed its marker.
The observer matched every byte of the D copy's first block at 0100h
when the protected reader returned FEh. The gateway took `JP NZ,0000h`
and skipped the transient jump. At the next fetch at 0100h the first
64 bytes matched the reloader. The console showed `READ ERROR`, no
marker, and a usable B0 prompt.

### Exit routes and restored state

The guided tests used the pinned CCPTEST selectors 0025 and 0028 and
ENTRYTST selectors 0026, 0027 and 0595. A COM starting with a single
RET also returned safely. The [three exit probes](../../tests/fixtures/conformance/rom-exit.mac)
started on B0, selected C7, set DMA to 0200h and redirected the operands
of both public jumps to working stubs inside the transient. Only the
0000h stub printed `VIA ZERO`.

| Exit | Observed transfer | Public 0000h stub |
| --- | --- | --- |
| JP 0000h | The stub forwarded to the saved WBOOT target | Ran |
| BDOS Function 0 | The [BDOS dispatcher](../../src/bdos/unified.mac) selected BIOS WBOOT | Bypassed |
| Entry RET | The original stack supplied F1ACh, the BIOS WBOOT vector | Bypassed |

At WBOOT the operands were still 0140h and 014Bh and DMA was 0200h.
At CCP entry the public jumps targeted F1ACh and D501h again, the
second jump led to BDOS at DF9Eh and DMA was 0080h. The live drive
and user were still C7. [CCP_RESTART](../../src/ccp/ccp.mac) restored
B0 before command input. This separates gateway reconstruction (0595)
from recovery of the saved command environment (0504).

### Why three RET cases remain open

This describes the earlier gateway. [Phase 2](#direct-ccp-return-without-wboot)
closes all three cases on the paired cpmsim builds.

The [full-TPA design](FULL-TPA-COM-LOADING.md) allows a transient to
overwrite the CCP. The [gateway](../../src/system/gateway.mac) pushes
the original WBOOT target before transferring to 0100h. That word is
valid for ordinary RET (0028). The earlier 0509 check established that
RET bypasses a temporary hook at 0000h. The new trace also follows the
saved target into BIOS WBOOT and the reloader.

The suite's `docs/ledger/Compatibility Ledger.txt` at `a9a878fc`
describes return without requiring warm start in 0027 and 0503, and
return through the CCP without WBOOT in 0509. All guided prompts
recovered, but the observed mechanism leaves those three requirements
unresolved. Their original skips remain in both ledgers. The record's
`withheld` field distinguishes them from unexamined cases. No change
to the full-TPA return design or earlier release evidence follows
from this campaign. Recheck the actual return target independently
before applying this evidence to another architecture.

### Repeat the termination checks

Use the [PATH campaign builds and XIP receipts](#repeat-the-path-checks),
the same simulator source tree and the pinned suite with both tracked
COM files. Run from the checkout containing the PATH evidence and use
a fresh output directory.

```sh
python3 -B tools/run_validation_rom_exit.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --ccp-listing "$BUILD/ccp/ccp.lst" --output "$OUT"
```

## Disk limits and drive resources

On 15 December 2026 the [disk runner](../../tools/run_validation_rom_limits.py)
at `c6bc297c` added six controlled passes to each
[ledger](evidence/2026-12-15-cpmsim-rom/rom-drive-resources.json).
The runner reproduced the prior ledger hashes. There are 109 required
cases open under the default policy and 107 in the combined ledger.
The three RET cases remain open.

### Independent directory and block limits

For 0516 and 0405, the [guest probe](../../tests/fixtures/conformance/rom-limits.mac)
used SOURCE.DAT with one full physical extent on each scratch disk.
Zero-length files consumed the remaining directory slots on one disk.
On the other, filler files occupied every remaining data block. The
332 KiB format uses byte allocation pointers and groups two logical
extents per physical extent. Both 692 KiB sets use word pointers and
one logical extent per physical extent.

| Disk geometry | SOURCE.DAT records | Free blocks with full directory | Free directory slots with full allocation before Make |
| --- | ---: | ---: | ---: |
| 332 KiB | 256 | 149 | 44 of 64 |
| 692 KiB | 128 | 333 | 277 of 320 |

The two conditions traded places between B and C on fresh copies. Each
assignment ran on protected ROM and conventional RAM for all three disk
pairs. All 12 sessions gave the same results by condition.

| Operation | Directory full | Allocation full |
| --- | --- | --- |
| Overwrite an allocated record, Function 21 | 00h | 00h |
| Grow into another extent, Function 21 | 01h | 02h |
| Grow to the same record, Function 34 | 05h | 02h |
| Make NEW.DAT, Function 22 | FFh | 00h on 332 KiB, 03h on 692 KiB |
| First sequential write to NEW.DAT | Skipped | 02h |

The two successful Make values identify the available slot within a
directory record. The last FF in a directory-full WRITE row marks a
skipped call. A rejected sequential growth left all 36 FCB bytes intact.
The successful overwrite changed one 128-byte record. Successful Make
also added one empty directory entry. Exact disk comparisons excluded
other changes. The runner checked SOURCE.DAT through cpmtools and ran
`fsck.cpm -n` before and after the protected sessions. RAM scratch disks
matched their protected counterparts before and after execution.

### Drive selection and DMA

For 0519, [COREMORE](../../tests/fixtures/conformance/coremore.mac)
selected A through D with BDOS Function 14. For each selection it
obtained the DPH through BIOS SELDSK and compared the pointers at
offsets 10 and 14 with BDOS Functions 31 and 27 respectively. The test
assumes no fixed pointer addresses. LIMITS checked the 15 DPB bytes and
the complete allocation vector before and after exercising each disk
and after returning to B. The vectors followed the media when swapped.

For 0420, COREMORE read AB through the Function 10 line buffer while
a separate 128-byte DMA buffer retained its fill pattern. A subsequent
read of BTONE.DAT used the same DMA without another Function 26.
Protected loader, system and BDOS stack margins were 44, 20 and 10 bytes.
As a negative control, a disposable COREMORE build read the ALV field
in place of the DPB field. All three protected disk sets reported a
0519 mismatch while the line-buffer check still passed.

### Physical error controls

For 0390 and 0391 the runner repeated the
[direct BIOS fault checks](#dma-transfers-and-write-types) on separate
private disks. Stock and observed protected boots ran on all three
sets. A short backing file produced BIOS READ status 05h. A read-only
file produced WRITE status 06h with no media changes. After access
was restored, read, write and readback each returned zero. The complete
BIOS traces matched the earlier 0457 hashes. The six sessions cover
the BIOS boundary. BDOS operator interaction remains separate.

### Repeat the disk checks

Use the same paired media as the [termination checks](#repeat-the-termination-checks).
Retain the pinned qualification simulator's source and build environment.
Run as an unprivileged user on a filesystem that enforces write permissions.
The runner uses cpmtools and creates a fresh output directory. Only the
runner's private scratch disks are suitable for LIMITS.

```sh
python3 -B tools/run_validation_rom_limits.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --output "$OUT"
```

## Controller retries and Bad Sector recovery

The [runner](../../tools/run_validation_rom_retry.py) at `3f207af5`
reproduced both previous ledger hashes and added nine controlled passes
on each disk set. The [record](evidence/2026-12-15-cpmsim-rom/rom-retry.json)
separates the old ROM identity from the new RAM and ROM media. There
are 100 required cases open by default and 98 in the combined ledger.
These totals carry earlier evidence forward. On the new images the
runner repeated the direct transfer and disk-limit checks, including
the directory and allocation failures with the drive roles reversed.

### Physical attempts

For 0392, an empty private C image yielded status 05h after one read on
the old build. A read-only image yielded 06h after one write. The
[adapter fix](BIOS-RETRY-0392.md#cpmsim) at `f1124979` made eleven
attempts in each case on all three sets. Comparing the assembled disk,
RAM resident and protected ROM binaries found 42 changed bytes in each,
all within the same 44-byte routine at E810h in RAM and F068h in ROM.
The boot and identity checks and protected execution driver passed on
all three pairs. Banked needs its own adapter and relocation review
before adopting the change.

A [private controller observer](../../tools/cpmsim_retry_controller.h)
logged command, attempt number, track, physical offset, transfer size,
DMA and status. In a separate run it injected one seek error and ten
consecutive read or write failures before allowing the host I/O. The
seek recovered on attempt two and both transfers recovered on attempt
eleven. Each deblocked write used one preread. BIOS traces matched
0457, including the exhausted failures. Stock, observed and injected
runs agreed on final disk contents and stack margins.

### Operator choices

The [guest](../../tests/fixtures/conformance/rom-operator.mac) opened
C:ONE.DAT, checked its 128 bytes and saw ordinary sequential EOF (01h).
The host then shortened or write-protected the private disk while the
guest waited. No failure was injected into the BDOS or BIOS. Each of
the four choices ran on stock ROM, observed ROM and conventional RAM
across all three sets, for 36 sessions.

| Cases | Observed behavior |
| --- | --- |
| 0393, 0394, 0581 | A final physical failure produced one `Bad Sector` prompt. No caller marker or CCP prompt appeared during a one-second wait. |
| 0395 | After the host restored access, pressing `I` resumed the interrupted call. The guest observed a zero result and CR advancing to one. |
| 0396, 0586 | Control-C abandoned the call without reaching its return marker. |
| 0397, 0587 | The CCP returned at B0 and ran a fresh D:FAULT V that reopened and verified the original C file. |

All four disks in each session matched their initial hashes. The ignored
write therefore illustrates why a normal-looking return cannot establish
persistence. The observed cursor and file contents confer no guarantee
under 0583–0585. For 0397 the [restart contract](BDOS-BAD-SECTOR-RECOVERY.md#conformance-cases)
specifies a working CCP after abort. Exact DRI machine state and diagnostic
wording remain outside this claim.

### Repeat the retry checks

Keep the three `7beae2c8` media directories from the
[PATH checks](#repeat-the-path-checks) as PREVIOUS inputs. Build the
same three inventories from `f1124979` in new directories and repeat
the XIP, identity and boot checks there. Use the same simulator, sources
and pinned suite as the disk checks. Run unprivileged on a filesystem
that enforces file permissions. The runner creates a fresh OUT directory.

```sh
for IMAGE in "$FOCUSED_332" "$FOCUSED_692" "$DEVELOPMENT_692"
do
  python3 -B tools/test_z80pack_retry.py --image-dir "$IMAGE" || exit 1
done
python3 -B tools/run_validation_rom_retry.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --previous-332 "$PREVIOUS_332" --previous-692 "$PREVIOUS_692" \
  --previous-development "$PREVIOUS_DEVELOPMENT" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --output "$OUT"
```

## Load rejection and the next command

The [runner](../../tools/run_validation_rom_reject.py) at `0844ac54`
verified the two previous ledger hashes and added five controlled
passes per disk set on the [retry builds](#repeat-the-retry-checks).
The [record](evidence/2026-12-15-cpmsim-rom/rom-reject.json) leaves
95 required cases open by default and 93 in the combined ledger.
The earlier cases carry forward from their recorded builds.

### Rejected images

For 0540, every candidate began with the same [entry marker](../../tests/fixtures/conformance/rom-reject.mac).
The valid C:FIT printed `ENTER` and returned via 0000h. From B0,
each rejection below was followed by a fresh SHOW invocation on B.
The runner checked the full console exchange under both default lookup
and `PATH $$`.

| Command | Expected and observed behavior |
| --- | --- |
| `C:FIT` | The 54,272-byte control ran at the default paired development limit. |
| `FIT` | Missing on B0. Only default lookup also tried A0. Both returned `?` directly to the CCP loop. |
| `D:FIT` | Only D was searched. The copy on C never ran. |
| `D:SHORT old.bin` | One 2,048-byte block loaded. Record 17 lacked an allocation. Status FEh led to warm restart and `READ ERROR`. |
| `C:OVER old.bin` | FIT plus one 128-byte record exceeded the limit. Status FFh led to warm restart and `FILE WILL NOT FIT`. |

On the observed protected boots the [instruction observer](../../tools/cpmsim_lookup_trace.h)
captured memory starting at 0100h before warm restart. The runner
matched all 2,048 bytes of SHORT and all 54,272 loaded bytes of OVER
against FIT. Both FEh and FFh skipped the gateway's transient jump.
The next fetch at 0100h matched the first 16 bytes of the reloader.
Missing files never reached argument preparation. Exact DRI diagnostic
presentation (0490) remains a separate question.

### Recovery arguments

SHOW printed both 12-byte default FCB fields and the counted command
tail. The protected trace independently captured them at entry with
DMA at 0080h. Each command below immediately followed the corresponding
failure above.

| Command | Checked result |
| --- | --- |
| `SHOW c:MiX.t d:q` | Drive codes 03h and 04h appeared at 005Ch and 006Ch (0013). |
| `SHOW a:ab*.c*` | The name expanded to `AB??????` and the type to `C??` (0014). |
| `SHOW x?z.?m b:?.d?t` | Each literal question mark occupied one position. Unused positions held spaces (0014, 0015). |
| `SHOW MiXeD.TxT` | The name held MIXED and three spaces, the type held TXT and the tail contained a leading space and `MIXED.TXT` (0015, 0020). |

All nine sessions ran 26 commands each across stock protected, observed
protected and paired RAM boots. Disk hashes stayed unchanged after setup.
The three protected traces matched all 252 expected events each. The
minimum protected stack margins were 44 bytes for the loader and 12
each for the system and BDOS. The COM ceiling and the reloader identity
are specific to this Standard configuration.

### Repeat the load rejection checks

Use the three new paired image directories and XIP receipts from the
[retry checks](#repeat-the-retry-checks), their CCP listing and the same
pinned suite and qualification simulator sources. Use a fresh OUT directory.

```sh
python3 -B tools/run_validation_rom_reject.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --ccp-listing "$BUILD/ccp/ccp.lst" --output "$OUT"
```

## Resident commands and DIR visibility

The [resident runner](../../tools/run_validation_rom_resident.py) at
`8a0165bf` reproduced both previous ledger hashes and added 0569, 0570,
0574, 0575 and 0578. The [record](evidence/2026-12-15-cpmsim-rom/rom-resident.json)
leaves 90 required cases open by default and 88 in the combined ledger.
Earlier passes remain tied to their recorded builds.

Each of the three disk sets ran under the default PATH and current-only
`PATH $$`. Each setting used fresh private disks for stock protected,
observed protected and paired RAM boots. All 18 sessions ran 86 commands
apiece. The [observer](../../tools/cpmsim_ccp_trace.h) recorded the live
drive and user at command input, dispatch decisions and selected BDOS
calls through 0005h. It stopped following the command at transient lookup.
The RAM controls checked console output and media contents.

### Precedence and search

For 0569, B0 held [marker COMs](../../tests/fixtures/conformance/ccpmark.mac)
named DIR, ERA, REN, TYPE, SAVE and USER. All six ran when prefixed
with `B:`. With no prefix, the core handled SAVE and the resident CPX
handled the other five commands. TYPE printed the two lines before 1Ah.
ERA removed DROP.TXT from D0 and left the other files intact.

For 0570, the runner compared the FCB passed to Search First (17), the
drive and user, the number of Search Next (18) calls and the console
output for 20 DIR commands per session.

- Blank DIR and `DIR *.*` agreed in B0 and B7. `DIR C:` kept the
  current user on C and returned to the original B prompt.
- B0's `DIR *.TXT` found three entries and displayed two, including
  the read-only file. `DIR T?O.*` also displayed the archive-marked DAT
  file. The runner checked the attribute bits directly on disk.
- An exact search for HIDDEN.TXT found a system entry and displayed no
  name. A missing name returned `NO FILE`. The tests pin this build's
  formatting without making a general ordering or spacing promise (0571).

### File effects and user selection

| Case | Evidence |
| --- | --- |
| 0574 | REN rejected a collision, an absent source and conflicting drives. Renaming BEFORE.TXT to AFTER.TXT on D0 preserved its contents and both names on D7. |
| 0575 | SAVE copied two pages from 0100h through 02FFh using four sequential writes. Close returned directory slot 1. Independent readback matched each build's own reloader bytes. |
| 0578 | USER selected each decimal value from 0 through 15. A transient in each area queried BDOS Function 32 with E=FFh before the next USER command restored B0. |

The runner compared the complete final D image with a separately
constructed image. The other three disks retained their initial hashes.
The protected SAVE trace also matched the source bytes at command entry.
The reloader bytes are specific to each layout. Recheck them independently
before adapting this test to Banked.

### Repeat the resident checks

Use the [load rejection inputs](#repeat-the-load-rejection-checks),
including the original CCP listing, the simulator sources and the
pinned suite. The runner requires cpmtools including cpmchattr. Choose
a fresh OUT directory.

```sh
python3 -B tools/run_validation_rom_resident.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --ccp-listing "$BUILD/ccp/ccp.lst" --output "$OUT"
```

## ERA, TYPE and resident error recovery

The [recovery runner](../../tools/run_validation_rom_recovery.py) at
`e88199f6` reproduced both prior ledger hashes and added three controlled
passes per disk set. The [record](evidence/2026-12-15-cpmsim-rom/rom-recovery.json)
leaves 87 required cases open by default and 85 in the combined ledger.
Earlier passes retain their original build identities.

Each of the three disk sets ran 30 commands on stock protected,
observed protected and conventional RAM boots under each PATH setting.
The 18 sessions used fresh private disks. The [observer](../../tools/cpmsim_lookup_trace.h)
paired each selected call at 0005h with its return address and stack
pointer. It recorded 195 events per default run and 193 with `PATH $$`.
The two additional events cover the A0 search for NOEXIST.COM.
The separate load rejection regression reproduced the previous
252-event traces on all three sets.

### ERA confirmation (0572)

From B0 the runner erased an exact name and then two partial-wildcard
matches on D0. Neither requested confirmation. Each complete wildcard
requested one BDOS Function 10 reply. The runner compared the full D
image after the first two commands and immediately before and after
each reply, giving eight snapshots per session.

| Selection | Reply | Result |
| --- | --- | --- |
| `D:*.*` | `N` | Unchanged |
| `D:????????.???` | `YY` | Unchanged |
| `D:*.*` with default PATH or `D:????????.???` with current-only lookup | `Y` | KEEP.TXT and LAST.BIN deleted |

The [resident ERA handler](../../src/cpx/era-resident.inc) accepts one Y.
The two-byte reply fills its input buffer, so the runner sends YY without
an additional carriage return. All 144 snapshots matched the expected
bytes. The D0 read-only and system files, five matching D7 names and
all data blocks remained intact. A, B and C retained their initial hashes.

### TYPE output (0577)

The runner compared the console bytes and the observed sequential
read results. ONE.TXT printed two lines. An empty file returned EOF
on its first read. A file starting with 1Ah produced no text after a
successful read. A three-record file stopped at 1Ah in the third record
after 263 bytes. A 256-byte file without 1Ah emitted every byte,
including a literal dollar sign, bell and backspace. Its third read
returned EOF. A missing file produced `NO FILE` without a record read.

### Command recovery (0579)

The runner issued `TYPE ONE.TXT` immediately after each of seven errors.
Every invocation printed the expected bytes from B0. The protected trace
showed no transient entry for any failed command.

- NOEXIST exhausted the selected lookup path. NAME.TXT was rejected
  even though NAME.COM was present.
- TYPE and ERA reported missing files. REN encountered an existing
  destination.
- SAVE rejected a count of 256. A valid one-page SAVE on C reached
  BDOS Make, which returned FFh with every directory slot occupied.
  The CCP reported `NO SPACE` and the entire C image remained unchanged.

### Repeat the recovery checks

Use the [resident check inputs](#repeat-the-resident-checks), the same
pinned simulator sources and a new output directory. All ERA and SAVE
targets are disposable media created by the runner.

```sh
python3 -B tools/run_validation_rom_recovery.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --ccp-listing "$BUILD/ccp/ccp.lst" --output "$OUT"
```

## CCP overlay and cold BOOT

The [restart runner](../../tools/run_validation_rom_restart.py) at
`b3813143` reproduced both prior ledger hashes and added two controlled
ENTRYTST passes. The [record](evidence/2026-12-15-cpmsim-rom/rom-restart.json)
leaves 85 required cases open by default and 83 in the combined ledger.
The new checks used the default PATH. Earlier results retain their
original build identities and PATH settings.

The focused 332 and 692 KiB sets and the development 692 KiB set each
ran the same 21 commands on stock protected ROM, observed protected ROM
and conventional RAM. All nine sessions passed. A through D matched their
respective initial hashes after every session. The [read-only observer](../../tools/cpmsim_restart_trace.h)
checked 52 events per protected trace, distinguishing the packed CCP
handoff from the running inner CCP at the command prompt.

### Programmed warm restart (0590)

The [RSTART probe](../../tests/fixtures/conformance/rom-restart.mac)
took a private stack at 3800h on entry, confirmed B with BDOS Function 25
and compared the first 24 live CCP bytes with the assembled entry code.
It set DMA to 0200h, complemented those bytes at 9201h–9218h and jumped
to 0000h. The protected trace showed the full inverted sequence and
private SP at both 0000h and BIOS WBOOT. The next B0 prompt had the
original bytes and DMA 0080h. DIR found the probe and a second invocation
verified the restored prefix and public state. No ordinary RET was attempted.

### Cold BOOT from B (0593)

Before each jump, RSTART saved the address of BIOS BOOT derived from the
WBOOT vector. It set DMA to 0200h, replaced 0000h–0007h with each pattern
below in turn and entered BOOT directly with C equal to 0Fh.

- Eight zero bytes
- Eight FFh bytes
- `00 AA 55 69 71 00 34 12`

At the first packed CCP instruction after each protected cold start, C,
the selected drive and 0004h all indicated A. DMA was 0080h and IOBYTE
was 95h. The jump at 0000h targeted F1ACh. The jump at 0005h targeted
D501h, which jumped to BDOS at DF9Eh. On all boots at A0, an unqualified
DIR missed RSTART.COM and an explicit B search found it. Switching to
B and running the verification command exercised the restored CCP,
BDOS and WBOOT again.

These checks cover public state on the Standard cpmsim layout. They
make no claim about clearing private RAM or preserving an application's
return environment. A Banked port would need its own live CCP location,
gateway targets and memory ownership checks.

### Repeat the restart checks

Use the [recovery check inputs](#repeat-the-recovery-checks) and a fresh
output directory. Keep the matching inner `ccp.bin` beside `ccp.lst`.
Run the destructive probe only through this private disk harness.

```sh
python3 -B tools/run_validation_rom_restart.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --ccp-listing "$BUILD/ccp/ccp.lst" --output "$OUT"
```

## Raw disk and character devices

The [device runner](../../tools/run_validation_rom_devices.py) at
`748ccbc0` reproduced both restart ledgers and added controlled passes
for four ENTRYTST cases. The [record](evidence/2026-12-15-cpmsim-rom/rom-devices.json)
leaves 81 required cases open by default and 79 in the combined ledger.
The new checks used the default PATH. Previous passes retain their
original build identities and settings.

The focused 332 and 692 KiB sets and the development 692 KiB set each
ran ten sessions. The raw disk, TTY and STAT checks ran on stock protected
ROM, observed protected ROM and conventional RAM. Each set also ran the
isolated auxiliary test on observed protected ROM. All 30 sessions passed.
Every private disk matched its initial hash after the session.

### Raw disk access (0600)

The [RAWIO probe](../../tests/fixtures/conformance/rom-raw-disk.mac)
opened C0 ONE.DAT with its read-only attribute set. The host located the
first data block independently from the disk geometry. Direct BIOS READ
returned the same 128 bytes as BDOS Function 20. Direct WRITE complemented
the record despite the file attribute. BDOS read back all 128 changed bytes.
A second direct WRITE restored the original record, which BDOS verified.

The host then substituted an empty file for the private C image. The
[controller trace](../../tools/cpmsim_retry_controller.h) recorded eleven
attempts with status 05h on each path at the same offset. No error injection
was enabled. Direct READ returned 05h to the caller without a diagnostic.
BDOS Function 20 encountered the same BIOS result, printed `Bad Sector`
and waited. The host restored C before sending Ctrl-C. The CCP returned
to B0 and a fresh invocation reopened and verified ONE.DAT.

### Character services (0606 and 0607)

The [PORTS probe](../../tests/fixtures/conformance/rom-devices.mac)
called each BIOS vector directly and then exercised the corresponding
BDOS function. The [observer](../../tools/cpmsim_devices_trace.h) checked
the order of calls, IOBYTE, port numbers and data bytes. The terminal
transcript and output files were checked separately.

| Service | Direct BIOS | BDOS | Destination with IOBYTE 95h |
| --- | --- | --- | --- |
| READER | Read R | Function 3 read r | Auxiliary input on port 5 |
| CONIN | Read C without echo | Function 1 echoed c | Console on port 1 |
| CONOUT | Literal tab | Function 2 expanded a tab after A to seven spaces | Console on port 1 |
| PUNCH | Sent P | Function 4 sent p | Auxiliary output on port 5 |
| LIST | Sent L | Function 5 sent l | Printer on port 3 |

With IOBYTE 81h the TTY handled READER and PUNCH through port 1. For 95h
the [private simulator builder](../../tools/run_validation_rom_transfers.py)
redirected both auxiliary FIFO names and rebuilt the matching cpmrecv
from pinned source. The port handlers stayed unchanged. The private
receiver captured exactly `Pp`, the printer captured `Ll` and neither
pair appeared on the console. No test data used the shared auxiliary
pipes. This establishes delivery to the local simulator receiver only.

### STAT assignments (0612)

The [IOCHECK probe](../../tests/fixtures/conformance/rom-iobyte.mac)
compared page-zero byte 0003h with BDOS Function 7 before and after each
STAT command. STAT DEV: displayed all four mappings correctly. Assigning
CON, RDR and PUN to TTY and LST to CRT in turn produced
`95 → 94 → 90 → 80 → 40` in hexadecimal. STAT rejected BOGUS for each
device with `Invalid Assignment`. All four attempts left 40h and the
displayed assignments intact. Restoring the fields in reverse order
produced `80 → 90 → 94 → 95`.

### Repeat the device checks

Use the [recovery check inputs](#repeat-the-recovery-checks) with the
pinned simulator sources including cpmrecv.c. No CCP listing is needed.
Choose a fresh output directory. Run RAWIO only on the disposable media
created by the runner.

```sh
python3 -B tools/run_validation_rom_devices.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --output "$OUT"
```

## Original DRI SUBMIT and XSUB

The [runner](../../tools/run_validation_rom_submit.py) at `d2755bcd`
reproduced both device ledgers and added **0620**. **0621 failed** with
the original XSUB on D501h. [Phase 3](#dri-xsub-on-the-paired-compatibility-build)
covers the paired D506h build. The [record](evidence/2026-12-15-cpmsim-rom/rom-submit.json)
keeps this failure separate from the passing BetterCP/M control. There
were 80 open required cases under the default PATH and 78 in the combined
ledger at this stage. Earlier passes retain their original inputs.

Each of three cases ran on stock protected ROM, observed protected ROM
and conventional RAM on all three disk sets. Of 27 sessions, nine verified
original SUBMIT, nine reproduced the original XSUB failure and nine
verified the native input provider. Every session started from fresh
private disks. The [observer](../../tools/cpmsim_submit_trace.h) followed
COM entry, warm restart, the XSUB entry decision and the actual Function 10
return buffer on protected ROM.

### Utility identity and command stream

The runner verifies SUBMIT.COM, XSUB.COM and IN42.COM against Git objects
in Investigation 042 of the pinned suite. The original SUBMIT and XSUB
are 1,280 and 768 bytes. For the separate native control it extracts the
1,024-byte BetterCP/M XSUB and BATCHIO.RSX from the protected development
disk. All hashes are in the record. Each case installs and reads back its
own B0 files and starts with `B:SUBMIT B:RUN42` from A0, avoiding PATH
fallback. The short scripts are specific to this check.

- **0620 passed.** A0 received three counted records in reverse order in
  `$$$.SUB`. LAST42 ran with FIRST, MIDDLE and FINAL in order, returning
  through BIOS WBOOT between commands. A directory search confirmed
  removal of the queue. The subsequent interactive command supplied
  CONSOLE to the same transient.
- **0621 failed.** In the five-record stream, XSUB reported
  `Xsub Already Present` on a clean system. IN42 blocked. After one
  second of silence the harness sent MANUAL. The returned count was six
  and the data was MANUAL. The CCP then tried to execute BATCH42 as a
  command, reported an error and discarded FINAL. The harness requires
  this exact failure to reproduce the diagnosis.
- **Native control passed.** With the same submitted records and DRI
  SUBMIT, BetterCP/M XSUB loaded BATCHIO. Without keyboard input, IN42
  returned seven bytes containing BATCH42 and the CCP executed FINAL.
  The protected gateway changed from D501h to CE01h. Explicit
  `RSX UNLOAD BATCHIO` restored D501h before the console marker.
  This confirms the [native lifecycle](173%20z80pack%20SUBMIT%20and%20XSUB%20Qualification.md)
  independently of the original utility's ability to install itself.

The media check reads the deleted queue's counted records directly. It
allows only the deleted scratch entries and their previously free data
records to differ on A. The native case also retires its RSX cache. All
pre-existing live entries and other bytes stayed intact. B, C and D
matched their installed hashes.

### Why DRI XSUB stops

At 0158h the pinned XSUB loads the low byte of the 0005h jump destination
from 0006h. At 015Bh it compares that byte with 06h. The protected trace
showed 01h from D501h. The conditional jump at 015Dh went straight to
0179h, which prints the already-present diagnostic. The signature check
at 0160h never ran. WBOOT and BDOS remained F1ACh and D501h. This
failure occurs before the installer can reserve memory or hook either
vector.

The [IMSAI fix](IMSAI-6-Compatibility-Fixes.txt) addresses both the
gateway and the foreign hook's lifetime. The [cpmsim RAM map](../../metadata/rom-profile-ram-z80pack.tsv)
places HISTORY at D504h–D5C3h and the 12-byte PD2 directory immediately
above it. A three-byte jump at D506h would overwrite HISTORY. A gateway
at D406h would lose two whole COM records. The existing five-byte
[profile adjustment](../../tools/build_profiles.py) moves the gateway,
HISTORY, RSX boundary, system and BDOS together. The protected build
also checks fixed descriptor operands in the
[relocated image](../../tools/build_rom_relocated_image.py).

For an isolated size check, apply the current ROM CCP link values from
`rom-ccp.json` in a disposable source export, as in the
[ROM builder](../../tools/build_z80pack_rom_boot.py). The unchanged
CCP carrier and PDS worker matched the original ROM inputs byte for byte.
Enable only the IMSAI conditional blocks in the indicated file for
each measurement, leaving the platform and links unchanged.

| Component | Baseline | With foreign hooks | Measured constraint |
| --- | ---: | ---: | --- |
| [CCP](../../src/ccp/ccp.mac) via build_ccp.py | 6,611 | 6,629 | 27 bytes remain in the 6,656-byte carrier |
| [PDS worker](../../src/system/pds-worker.mac) via build_pds_worker.py | 1,591 | 1,685 | Build rejects the worker at the current 1,598-byte limit |

The 16-record cpmsim worker slot holds 2,048 bytes. Loaded at 1700h,
the measured worker ends at 1D95h exclusive, 107 bytes below the
reloader's 1E00h floor. These initial measurements cover isolated assembly only. The paired
experiment below tests the shifted layout and warm restart separately.

### Repeat the submission checks

Use the [restart check inputs](#repeat-the-restart-checks), the pinned
suite including its Investigation 042 reference files, and a new output
directory. A successful runner exit verifies the recorded outcomes,
including the negative case for 0621.

```sh
python3 -B tools/run_validation_rom_submit.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --ccp-listing "$BUILD/ccp/ccp.lst" --output "$OUT"
```

## Console character input and output

The [character runner](../../tools/run_validation_rom_character.py)
ran 29 individual CONSTEST cases on each maintained D501h disk set
and on the paired RAM disks. All 174 executions passed. Only the 29
distinct protected cases count towards coverage. The original DRI XSUB
failure remains open.

| Cards | BDOS functions | Observations |
| --- | --- | --- |
| 0052–0058 | 2 and 9 | Single characters, dollar as data or terminator, empty string, address and embedded CR/LF |
| 0059–0062 | 2 and 9 | Formatted TAB after A produced seven spaces, including when Function 2 printed A and Function 9 printed TAB |
| 0075–0077 | 6 | D and Q appeared unchanged. The TAB between A and B was a single 09h byte |
| 0081–0085 | 6 and 11 | No-key reads returned 00h without input. K and U returned 4Bh and 55h without echo. Status was zero after consuming the start key |
| 0091–0100 | 1 | Blocking input, returned characters, graphic and control echo, backspace and TAB with shared column state |

The runner checks the pinned CONSTEST.COM and reads back its B0
installation. It compares each response with independently specified
bytes before sending Y. It then checks the transcript again, including
the case number, single required pass, summary and prompt. For 0092,
the runner requires one second of silence before supplying B. For
0081 and 0082, it sends no key before the result and allows one second
for the response after the probe heading. These are host observation
windows, not CPU timing measurements.

CONSTEST displays the editing effects of backspace and TAB in 0097,
0098 and 0100 but does not preserve the returned A register. A
[companion transient](../../tests/fixtures/conformance/rom-echo.mac)
compares A with 08h and 09h immediately after Function 1. The runner
also requires the echoed backspace and seven spaces after A. The
measurements cover the output stream. Physical screen rendering,
printer echo and scrolling control are separate checks.

The [record](evidence/2026-12-17-cpmsim-rom/rom-character.json)
includes the exact response bytes, test and image identities, disk
and transcript hashes and stack margins. Command responses matched
across all six sessions. No installed disk changed. Minimum spare
stack space was 44 bytes for the loader, 20 for the system and 12 for
BDOS on these protected runs. Both ledgers reproduced their previous
hashes before the same 29 required rows moved from `NOT_CAPTURED` to
`PASS_CONTROLLED`. This leaves 51 open by default and 49 when the
two earlier current-only PATH cases are included.

### Repeat the character checks

Use the same three maintained images, simulator and pinned suite as
the [submission checks](#repeat-the-submission-checks). Choose a new
output directory. The private XSUB export uses a different layout.

```sh
python3 -B tools/run_validation_rom_character.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --output "$OUT"
```

The runner writes `rom-character.json`, `default/cards.tsv` and
`cards.tsv` under the output directory. The previous ledgers are
under `previous/default` and `previous/combined`.

## Buffered console input

The [Function 10 runner](../../tools/run_validation_rom_buffered.py)
checked 17 required CONSTEST cases on each of the three maintained
D501h disk sets. Each set ran on the stock protected simulator, a
protected simulator with a [read-only observer](../../tools/cpmsim_buffer_trace.h)
and the paired RAM system. All nine sessions produced identical command
responses. Each required case counts once per disk set.

| Cards | What the caller and operator saw |
| --- | --- |
| 0106–0109 | Function 10 used the buffer in DE. The caller supplied the limit at DE+0 and received the count at DE+1 and data starting at DE+2. |
| 0111–0114 | CR and LF ended input and stayed out of the count. Ordinary characters echoed. A one-byte buffer returned on the first key. |
| 0115–0116, 0122 | Both Backspace and DEL removed B from AB. Editing stopped at the prompt margin. |
| 0117 | Initial Ctrl-C took the warm restart path. The CCP accepted and ran the next command. |
| 0118–0121 | Ctrl-E continued on a new line and Ctrl-R redisplayed the line. Both retained ABCD. Ctrl-U and Ctrl-X discarded AB and returned CD with distinct visible editing effects. |
| 0123 | The caller received two bytes, AB. The following byte retained the A5h test pattern. Applications use the count. Card 0110 leaves unused bytes unspecified. |

For the 16 returning cases, the runner compares the exact echo and
reported buffer with the expected bytes before confirming the result.
The observer independently records the maximum on entry, counts BIOS
CONIN calls and reads the buffer at the caller's return address and
stack pointer. For 0117, the observer saw a single input call, a jump
through 0000h and WBOOT with the Function 10 call still outstanding.
CONSTEST produces no score for this case. Credit also requires a fresh
prompt and successful execution of the next transient.

The [companion transient](../../tests/fixtures/conformance/rom-buffer.mac)
tries Backspace and DEL at the left edge of a five-column prompt,
types and erases A, tries another erase and enters X. Only the A was
erased. CONSTEST exercises a maximum of 255 with a short line, so the
companion also fills all 255 positions without Enter. The trace shows
exactly 255 CONIN calls. The transient checked both header bytes, the
entire repeating alphabet and a guard byte just past the allocation.

The [run record](evidence/2026-12-17-cpmsim-rom/rom-buffered.json)
includes inputs, expected edited bytes, trace and transcript hashes,
media identities and stack margins. Installed disks remained unchanged.
Minimum spare stack space was 44 bytes for the loader, 20 for the
system and 12 for BDOS. Both previous ledger hashes reproduced before
the 17 rows moved from `NOT_CAPTURED` to `PASS_CONTROLLED`. The default
ledger has 34 required cases open. Including 0493 and 0494 under
`PATH $$` leaves 32 open.

### Repeat the buffered checks

Use the [character check inputs](#repeat-the-character-checks) and
a fresh output directory. The simulator source tree is needed to
build the observer. Both protected builds run the guard controls.

```sh
python3 -B tools/run_validation_rom_buffered.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --output "$OUT"
```

The runner writes `rom-buffered.json`, `default/cards.tsv` and
`cards.tsv`. Each disk set retains the three transcripts and the
observer's `observed/buffer.trace`.

## Console scrolling and printer echo

The [flow runner](../../tools/run_validation_rom_flow.py) measured eight
required cases on the same three D501h images. Each ran under the stock
and observed protected simulators and on its paired RAM system. The
[FLOW transient](../../tests/fixtures/conformance/rom-flow.mac) makes
the calls directly. In the pinned CONSTEST source, 0063 sends its stream
through PUTS, which selects Function 9. Counting that stream as Function
2 would leave the single-character output path untested.

| Cards | BDOS path | Result |
| --- | --- | --- |
| 0063, 0064 | Function 2 character and Function 9 string | With Ctrl-S queued, T and STR each waited for Ctrl-Q. |
| 0101 | Function 1 echo | The BIOS supplied X, Ctrl-S and Ctrl-Q in that order. Only then did X appear and the call return X. |
| 0078 | Function 6 direct output | A dot appeared without a resume key. Direct input then returned the pending Ctrl-S. |
| 0102, 0065, 0066 | Functions 1, 2 and 9 with echo enabled | The logical printer captured the echoed G, the digit 2 and the formatted text around the direct marker. |
| 0079 | Function 6 during printer echo | The console showed `PRINT[N]` and LIST received `PRINT[]`. Direct input returned the queued Ctrl-P. Echo remained active through the closing bracket and OFF prompt. |

Function 11 checks that a key is available before the formatted and
direct output trials. For Function 1 the host sends X and Ctrl-S
together. The [observer](../../tools/cpmsim_flow_trace.h) records the
BDOS selector and BIOS byte order. It also distinguishes Function 6
output from its subsequent input call. Only the latter checked status
and read a key. The final Ctrl-P disabled echo before H. The complete
printer capture was `G2PRINT[]OFF>` in every session.

Across the nine sessions the host measured 27 silent intervals of
1,000–1,005 ms before sending Ctrl-Q. These are host observation
windows. The runner repeats the three pause checks on separate
332 KiB copies, substituting K for Ctrl-S one check at a time. Each
run must detect the premature byte and exit with status 2 at the
correct position. All three did.

The [record](evidence/2026-12-17-cpmsim-rom/rom-flow.json) contains
the observed event sequence checked against the fixture, measured
intervals, console and printer bytes, negative controls and hashes.
Disk contents stayed unchanged after installation. The minimum spare
stack margins were 44 bytes for the loader, 20 for the system and 12
for BDOS. Both buffered ledgers reproduced before eight rows moved
from `NOT_CAPTURED` to `PASS_CONTROLLED`. This leaves 26 open by default
and 24 when the two earlier current-only PATH checks are included.

### Checking the earlier timing tests

An early-output control exposed a problem with the multiline Expect
pattern block when combined with an inline timeout option. The retry,
submission and character runners now set the timeout before entering
the block and restore it afterwards. The device runner inherits the
retry check. All three blocks rejected deliberately early output.

The transfer and operator fixtures now start cpmsim with `-mE5`.
A random power-up byte at 3FFEh had matched the A9h trace flag and
recorded 404 boot operations before the transfer probe began.
Initializing RAM keeps the flag clear until the guest enables tracing.
Rerunning the retry, device, submission and character campaigns reproduced
both ledger hashes for each campaign. The original DRI XSUB result
remains open on D501h.

### Repeat the flow checks

Use the [buffered check inputs](#repeat-the-buffered-checks) and
a fresh directory. The runner uses the pinned catalog and ledger
to verify the ownership and classification of the eight cases.

```sh
python3 -B tools/run_validation_rom_flow.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --output "$OUT"
```

The runner writes `rom-flow.json`, `default/cards.tsv` and `cards.tsv`.
Each session keeps its transcript, `printer.txt` and `pauses.txt`. The
observed sessions also keep `flow.trace`.

## Read-only files and CCP user selection

The [directory runner](../../tools/run_validation_rom_readonly.py)
selected the three manual DIRTEST cases individually on the maintained
D501h images and their paired RAM systems. The earlier `/SAFE` run
omitted these cases because an error can end the transient and USER
requires a separate CCP command. All three cases passed on each of
the six boots.

| Case | Test | Result |
| --- | --- | --- |
| 0370 | Function 19, Delete | Returned FFh. Search First still found BTATTR.TMP in slot 03h. |
| 0371 | Function 23, Rename | Returned FFh. Search First still found BTRNSRC.TMP in slot 03h. |
| 0567 | CCP USER and Function 32 | After USER 1 the B1 copy of DIRTEST reported user 01h. The B0 copy left the case untested before the switch and again after USER 0. |

DIRTEST clears the attribute and removes each temporary file before
returning. Snapshots taken at the next prompt showed the expected
deleted entry in B slot 3 after each case. That check covers cleanup.
A [second program](../../tests/fixtures/conformance/rom-readonly.mac)
independently tests persistence on files whose data can be read back.

### Comparing writable and read-only files

The runner creates REMOVE.DAT and SOURCE.DAT in C0, each containing
257 distinguishable records (32,896 bytes), plus same-named files in
C7. It copies the disk to D and sets the read-only bit on every
directory entry for the two D0 files. The runner checks that these
bits account for every difference between the starting disks. Each
file in user 0 spans two directory entries on the 332 KiB format and
three on the 692 KiB format.

From B0, `ROTEST C:` and `ROTEST D:` use the drive byte from the CCP
argument FCB. Both calls supply plain filenames. The program requests
deletion of REMOVE.DAT followed by renaming SOURCE.DAT to TARGET.DAT.
It emits the two results in order.

| Drive | Delete | Rename | Complete disk comparison |
| --- | --- | --- | --- |
| C | 00h | 00h | All REMOVE entries in user 0 were deleted and all SOURCE entries in user 0 became TARGET. Only those directory bytes changed. |
| D | FFh | FFh | Every byte matched the initial read-only image. |

Independent cpmtools readback verified both protected files and the
renamed writable file. Both user 7 copies on each drive survived.
The [run record](evidence/2026-12-17-cpmsim-rom/rom-readonly.json)
includes the command sequence, hashes for the payloads and disk
snapshots, transcript hashes and stack margins. Protected runs retained
44 bytes of spare loader stack, 20 for the system and 12 for BDOS.
Both earlier ledger hashes reproduced. Only 0370, 0371 and 0567 moved
from `NOT_CAPTURED` to `PASS_CONTROLLED`. There are 23 required cases
open by default and 21 when the two earlier PATH checks are included.

### Repeat the directory checks

Use the three maintained images, simulator and pinned suite from the
[flow checks](#repeat-the-flow-checks) with a fresh output directory.

```sh
python3 -B tools/run_validation_rom_readonly.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --output "$OUT"
```

The runner writes `rom-readonly.json`, `default/cards.tsv` and
`cards.tsv`. The protected and RAM directories keep the transcripts,
B snapshots, starting C image and final disks.

## Reader, Punch, List and IOBYTE

The [character device runner](../../tools/run_validation_rom_iofields.py)
exercised all 256 IOBYTE values with the default DMA address of
0080h and again with 4000h selected. The same [FIELDS program](../../tests/fixtures/conformance/rom-iofields.mac)
ran on all three D501h disk sets. Each set used two protected boots
and one paired RAM boot. Only one protected boot per set recorded
instruction and port activity.

All nine sessions used private Reader and Punch pipes. The runner
rebuilt the pinned cpmsim sources and the matching cpmrecv helper
with per-session pipe names. Both simulator builds passed the ROM
guard controls. The unobserved build ran the protected and RAM
comparisons. The [observer](../../tools/cpmsim_iofields_trace.h)
extended the [device trace](../../tools/cpmsim_devices_trace.h)
for the second protected run. No shipped simulator or OS files changed.

| Cards | Check | Result |
| --- | --- | --- |
| 0436, 0438 | Queue Q through Function 2 lookahead, then read Ctrl-C, Ctrl-P, Ctrl-S, TAB and R from PTR | Each Function 3 made one READER call and returned its byte without console echo. Q remained pending through all five calls and Function 6 recovered it. |
| 0439, 0440 | Send a graphic byte, TAB and Ctrl-P through Functions 4 and 5 | PUNCH received 50h 09h 10h and LIST received 4Ch 09h 10h. A subsequent Function 2 TAB produced seven spaces after A. Z appeared only on the console. |
| 0442, 0444 | Set each byte with Function 8 and compare Function 7 with 0003h and the requested value | All values matched. Each combination also drove an actual Reader, Punch, List and console input/output trial. |
| 0445 | Follow the BDOS selector through the BIOS jump table to the port | Functions 3, 4 and 5 always entered READER, PUNCH and LIST. The BIOS selected the physical endpoints. |
| 0448 | Watch both 128-byte DMA buffers during the marked calls | Neither buffer was accessed. The selected DMA pointer stayed fixed and both sentinel patterns survived each pass. |

The host independently predicted the input bytes, output streams and
port events for these cpmsim assignments. EOF means 1Ah. A discarded
output produced no port write. BAT used the selected Reader and List.

| Field | 0 | 1 | 2 | 3 |
| --- | --- | --- | --- | --- |
| CON, bits 1–0 | TTY | CRT | BAT | EOF or discard |
| RDR, bits 3–2 | TTY | PTR | EOF | EOF |
| PUN, bits 5–4 | TTY | PTP | Discard | Discard |
| LST, bits 7–6 | TTY | CRT | LPT | Discard |

Each observed boot matched 2,584 BDOS calls and 2,582 BIOS calls.
The runner compared the entire console response, 134 Punch bytes and
166 printer bytes in every session. The guest restored IOBYTE 95h
and DMA 0080h before exiting. In separate control runs the observer
caught deliberate reads at 0080h and 4000h and writes at 00FFh and
407Fh. Each control required both the address and exit status 86.

The [record](evidence/2026-12-17-cpmsim-rom/rom-iofields.json) includes
stream bytes per DMA selection, trace and transcript hashes, observer
addresses, simulator identities and disk hashes. The disks remained
unchanged after setup. Protected runs retained 44 spare loader stack
bytes, 20 system bytes and 12 BDOS bytes.

Both previous ledger hashes reproduced before five CONSTEST rows moved
from `NOT_CAPTURED` and three BIOSTEST rows from `-` to `PASS_CONTROLLED`.
At this stage the required `NOT_CAPTURED` count reached zero, leaving
15 default cases and 13 combined cases marked `-`.
These results cover the generic requirements. The separate IOBYTE
routing profile remains outside these totals.

### Repeat the character device checks

Use the maintained images, simulator source tree and pinned suite from
the [directory checks](#repeat-the-directory-checks) and a fresh output
directory.

```sh
python3 -B tools/run_validation_rom_iofields.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --output "$OUT"
```

The runner writes `rom-iofields.json`, `default/cards.tsv` and
`cards.tsv`. Each observed directory retains `devices.trace` and
`fields.trace` alongside the console and peripheral captures.

## File and disk write protection

The [protection runner](../../tools/run_validation_rom_protection.py)
ran eight cases on each maintained disk set. Each set booted once with
the protected ROM, once with the same ROM under a private simulator
observer and once with the paired RAM system. All three sessions used
the same B, C and D images and the pinned suite programs.

| Cases | Operation | Required result |
| --- | --- | --- |
| 0368, 0369 | Sequential and random writes to record zero of B0:`BTRO.DAT` | `File R/O` |
| 0379 | Make D:`ROTEST.TST` | `Disk R/O` |
| 0380, 0381 | Sequential and random writes to record zero of D:`BTFULL.DAT` | `Disk R/O` |
| 0382 | Delete D:`BTREL.DAT` | `Disk R/O` |
| 0383 | Rename D:`BTREL.DAT` to D:`BTREN.DAT` | `Disk R/O` |
| 0384 | Make D:`ROGUARD.TST` and check for mutation | `Disk R/O` and unchanged media |

Each rejection abandoned the caller through 0000h and BIOS WBOOT.
The CCP returned to B0 and accepted `DIR BTRO.DAT` after each command.
A snapshot of the target disk at every prompt matched its initial
image. All disks also matched at shutdown. The protected runs retained
44 spare loader stack bytes, 20 system bytes and 12 BDOS bytes.

For 0368 and 0369, the [observer](../../tools/cpmsim_protection_trace.h)
saw the attribute set in the open FCB and a clear disk protection
vector. The DMA buffer held 128 copies of E7h. Two additional stock
ROM boots per set each cleared only the read-only bit on a fresh
copy of B before running one case. Both writes returned success and
changed exactly the intended record. RANDTEST correctly reported a
failed protection test on these writable controls. They receive no
ledger credit.

D had free directory slots and every allocation block in use.
Function 28 changed the protection vector from 0000h to 0008h before
each attempted operation. The two D writes supplied the same zeros
already on disk, so comparing the images alone could miss a write.
The observer also checked the BDOS call, FCB, record and DMA contents
where applicable, rejected any BIOS WRITE during the transient, and
compared the allocation vector at the attempted operation and at
0000h before relogin. It checked 21 bytes on the 332 KiB disk and 44
on each 692 KiB disk.

The [record](evidence/2026-12-17-cpmsim-rom/rom-protection.json)
retains the input, transcript, trace, disk and snapshot hashes.
Both preceding ledgers reproduced before the eight rows changed from
`-` to `PASS_CONTROLLED`. Seven default cases remained open at this stage. They covered
entry RET (0027, 0503, 0509), media change (0143), PATH lookup
(0493, 0494) and original XSUB (0621). Five remained open when 0493
and 0494 use `PATH $$`. Explicit Function 28 protection does not
establish automatic detection of a changed disk.

### Repeat the protection checks

Use the same inputs as the [character device checks](#repeat-the-character-device-checks)
and a fresh output directory.

```sh
python3 -B tools/run_validation_rom_protection.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --output "$OUT"
```

The runner writes `rom-protection.json`, `default/cards.tsv` and
`cards.tsv`. Each observed directory retains `protection.trace`.
The separate `0368` and `0369` directories contain the writable controls.

## Logged media replacement

A directory checksum mismatch on B made that drive read-only on
all three cpmsim disk sets. The [runner](../../tools/run_validation_rom_media.py)
repeated each exchange on protected ROM and paired RAM. The
[guest program](../../tests/fixtures/conformance/rom-media.mac) used
public BDOS calls and kept B selected throughout the exchange. This
extends the [earlier storage test](CPMSIM-ROM-COVERAGE-1.x.md)
by reading B again without first evicting its directory via A.

The program runs from C, finds A:`STAT.COM`, selects B and reports the
DPB checksum count. After finding B:`OLD.TXT`, it waits for input.
The host replaces the contents of the open private B image in place.
The replacement changes only the three letters of the filename. The
data record, allocation and all other directory bytes stay identical.

Functions 24 and 29 returned the following login and read-only vectors.
Bits 0, 1 and 2 represent A, B and C respectively.

| Boundary in the reset run | Logged in | Read-only |
| --- | --- | --- |
| Before exchange and before rereading B | 0007h | 0000h |
| After finding NEW.TXT in a changed, checked record | 0007h | 0002h |
| After Function 37 with mask 0002h | 0005h | 0000h |
| After finding NEW.TXT again | 0007h | 0000h |
| After making and closing CREATED.TXT | 0007h | 0000h |

Without the reset, Make reported `Disk R/O` and the CCP accepted
`DIR B:`. The entire replacement image survived unchanged. With the
reset, exactly one unused 32-byte directory entry became an empty
`CREATED.TXT`. The host compared images before exchange, after
exchange, at the next prompt and at shutdown. It also extracted the
original 128-byte payload under its expected name.

### Limits of detection

The directory checksum is the sum of a 128-byte record modulo 256.
Changing OLD to NEW adds 11. Changing OLD to DOL preserves the sum.
The guest found DOL but B stayed writable, just as it did when the
host reinstalled the identical image. Neither control attempted a write.

| Disk set | Directory records, zero-based | Records checked | Last rejection tested | First unchecked change tested |
| --- | --- | --- | --- | --- |
| 332 KiB focused | 0–15 | 0–15 | 15 | All records checked |
| 692 KiB focused and development | 0–79 | 0–31 | 31 | 32 |

Both 692 KiB sets found NEW in record 32 with a clear read-only
vector. The same substitution in record 31 triggered protection.
On these disks, 128 of 320 directory entries fall within the checked
region. Always reset the drive after exchanging disks. A replacement
can go undetected even when the new directory is readable.

The [run record](evidence/2026-12-17-cpmsim-rom/rom-media.json)
covers 34 boots, five scenarios on the 332 KiB set and six on each
692 KiB set, each with both boot systems. Protected runs left 44
loader, 18 system and 12 BDOS stack bytes free. Both prior ledgers
reproduced before 0143 alone moved to `PASS_CONTROLLED`. BDOSTEST's
original returning status remains `-`. The external test covers the
response to detected changes under the pinned OR-0143 definition.

### Repeat the media checks

Use the [protection check inputs](#repeat-the-protection-checks)
and a fresh output directory.

```sh
python3 -B tools/run_validation_rom_media.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --output "$OUT"
```

The runner writes `rom-media.json`, `default/cards.tsv` and `cards.tsv`.
Each session retains its terminal capture and private B snapshots.

## Isolated DRI XSUB prototype

**Original DRI XSUB worked with the default owners on all three paired
cpmsim disk sets.** It still failed with the minimum and maximum owner
settings on the focused 332 KiB protected disk. The
[experiment record](evidence/2026-12-15-cpmsim-rom/rom-xsub.json)
is separate from the D501h ledger. Card 0621 stays open. The maintained
images, normal 56 KiB cpmsim release and other platform limits are unchanged.

### Shift and ownership checks

The [driver](../../tools/prototype_cpmsim_xsub.py) exports `c06869c3`
and applies the [layout changes](../../tests/fixtures/conformance/rom-xsub/layout.patch)
inside that export. The first build shifts the gateway, HISTORY, RSX
boundary, system and BDOS by five bytes with foreign hooks disabled.
HISTORY occupies D509h–D5C8h, followed by PD2 at D5C9h–D5D4h. The RAM
initializer ends at DE82h exclusive, leaving 126 bytes below DF00h.
Relocation accounts for 786 packed references, 16 template fixups and
three already-correct words. The boot entry is FE19h with 453 bytes
left in ROM. A private simulator build moves both stack watches by
five bytes. CPU and DMA write protection remain enabled for ROM runs.

Only after the first protected qualification does the driver apply the
[resident changes](../../tests/fixtures/conformance/rom-xsub/resident.patch).
The paired cpmsim export uses the existing IMSAI capture and rebind
logic. The 1,685-byte worker leaves 107 bytes below the reloader at
1E00h. The protected CCP uses 6,630 of 6,656 bytes. The shift-only
image and all three paired builds passed protected execution, storage,
CONFIG, capacity, recovery and image identity checks.

### Default lifecycle

With HISTORY 192 and MCL/VAR off, the [lifecycle check](../../tests/fixtures/conformance/rom-xsub/qualify.py)
ran on focused 332 KiB, focused 692 KiB and development 692 KiB media.
It repeated the DRI sequence on protected, traced protected and paired
RAM boots. Plain SUBMIT and native BATCHIO also passed separately on
each protected image.

1. The original installer saw 06h at 015Bh, reached 0160h and installed
   its own WBOOT and BDOS targets at CB2Fh and CB06h. IN42 received
   seven bytes, `BATCH42`, without console input. FINAL ran and the
   submission file disappeared. The check verified the five reverse
   records and limited disk changes to the deleted queue.
2. The worker retained the whole page starting at CB00h. The protected
   trace showed CB06h at 0050h, CB2Fh at 0052h, flag 1 at 0054h and
   D506h at 0056h. This range follows the CCP scratch ending at 004Fh
   and precedes the default FCB at 005Ch. The reservation spans 2,566
   bytes. It costs 20 complete 128-byte COM records.
3. A later IN42 waited for console input and returned the six bytes
   `MANUAL`. XSUB restored WBOOT first. The protected trace showed
   F1A7h/CB06h at warm entry, then F1A7h/D506h with the flag clear at
   the next COM entry. A subsequent console command ran normally.

| Default profile | Largest COM run | First COM rejected |
| --- | ---: | ---: |
| Before XSUB | 54,272 | 54,400 |
| XSUB active | 51,712 | 51,840 |
| After release | 54,272 | 54,400 |

The [active probe](../../tests/fixtures/conformance/rom-xsub/active.mac)
checks both public vectors, the private ceiling and the payload through
CAFFh. The original paired STAT MEM could no longer identify the BIOS
through the intercepted WBOOT. The experimental version checks the
worker state, active targets, XSUB signature and saved vectors before
using the saved WBOOT. It reports CB00h–D505h separately and restores
the ordinary map after release. The harness compares every map row.

### Nondefault failures

With all three owners disabled the bare gateway is D5C6h. With HISTORY
384, MCL 128 and VAR 512 it is D1C6h. Both protected traces showed C6h
at 015Bh and 015Dh, then 0179h and `Xsub Already Present`. Neither
installed the hook. IN42 waited for the console, consumed `MANUAL` and
the CCP treated BATCH42 as a command. FINAL never ran. The runner
requires these exact failures as controls.

### Repeat the prototype

Use the guarded simulator source tree and pinned Investigation 042
suite from the [submission checks](#repeat-the-submission-checks).
Run in a checkout containing the pinned commit with a fresh output path.
The driver builds its own images and simulator copies there.

```sh
python3 -B tools/prototype_cpmsim_xsub.py \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --output "$OUT"
```

## XSUB across all 32 PDS configurations

The [matrix runner](../../tests/fixtures/conformance/rom-xsub/matrix.py)
used the isolated D506h prototype and private copies of the focused
332 KiB protected disk. It tested all 32 combinations from the
[PDS layout](../../tools/pds_layout.py) twice. The
[measurements](evidence/2026-12-15-cpmsim-rom/rom-xsub-matrix.json)
include the second run. Capacity, gateway bytes, stack margins and DRI
decision traces agreed across runs. Card 0621 remains open on D501h.

For each setting the runner checked the full STAT MEM map and actually
loaded a COM through the last complete record. The next record was
rejected. Snapshots of the boundary agreed before and after both loads.
All 64 checks per run passed, half with TEST loaded. TEST moves the
gateway down 1,536 bytes, preserving its low byte. Its service returned
5253h after the oversized load. The separate original XSUB checks
started with no RSX loaded.

### Address and capacity tradeoff

Subtract the three owner lengths from D5C6h to obtain the prototype's
bare gateway. The corresponding maintained gateway is five bytes lower.
That five-byte shift preserves the number of complete COM records in
all 32 layouts. Original XSUB still requires the low byte 06h.

| Low byte | Configurations | Original XSUB | Bytes to move down to xx06h | COM records lost |
| --- | ---: | --- | ---: | ---: |
| 06h | 4 | Installed and released | 0 | 0 |
| 46h | 12 | Rejected | 64 | 0 |
| 86h | 4 | Rejected | 128 | 1 |
| C6h | 12 | Rejected | 192 | 1 |

The last two columns model a possible alignment rule. This first run used
the unpadded prototype. A COM starts at 0100h and loads in 128-byte records.
For example, D546h and D506h both admit 54,272 bytes. Moving D5C6h down
to D506h reduces 54,400 bytes to 54,272. Aligning every configuration
this way costs a record in **16 of 32** settings. No alignment policy
has been adopted.

| HISTORY | MCL | VAR | Successful gateway | Maximum COM before XSUB |
| ---: | ---: | ---: | --- | ---: |
| 192 | 0 | 0 | D506h | 54,272 |
| 192 | 0 | 256 | D406h | 54,016 |
| 192 | 0 | 512 | D306h | 53,760 |
| 192 | 128 | 128 | D406h | 54,016 |

Each success delivered BATCH42, ran FINAL, accepted MANUAL on a later
console read and restored the original public vectors and private
ceiling. The other 28 entered 0179h before installation. The observer
samples CB2Bh and CB2Dh at fixed addresses. Only the default installation
uses those locations for its saved vectors. The matrix compares the
worker fields and live vectors independently of those samples.

## XSUB and warm reconstruction

The [ownership checks](../../tests/fixtures/conformance/rom-xsub/ownership.py)
compare the protected monitor with the traced build on the same focused
disk. Both reproduced the following [outcomes](evidence/2026-12-15-cpmsim-rom/rom-xsub-ownership.json)
with default PDS choices. The checks deliberately require the known
failures for this pinned prototype.

**TEST loaded before XSUB.** TEST moved the gateway to CF06h. XSUB
installed C52Fh and C506h with a C500h ceiling. TEST returned 5253h
before, during and after XSUB. BATCH42 and FINAL completed. While both
were active, STAT MEM reported that it could not identify the BIOS.
The prototype checks the saved gateway against PDS low minus three,
which assumes an empty native RSX chain. After MANUAL the map showed
52,736 bytes and TEST alone. Unloading TEST restored 54,272 bytes.

**Stale page-zero state.** A disposable COM set the saved WBOOT word
at 0052h to zero and the saved ceiling at 0056h to D486h, then jumped
to warm boot. No RSX or XSUB was installed. With 0054h clear, two
successive STAT MEM calls showed D506h and 54,272 bytes. Changing only
0054h to one made the worker restore D486h. Both calls then reported
a fictitious 128-byte RSX and 54,144 bytes. The capture path trusts
the saved ceiling when the current WBOOT differs from the saved one.

**RSX LIST after the stale flag.** In a [separate diagnostic](evidence/2026-12-15-cpmsim-rom/rom-xsub-list.json),
none of six private replays produced a normal listing. Two returned
without a listing, two halted early, one lost the prompt and one
triggered the ROM write guard. The four disk images were unchanged.
The exact symptom varied. The cause of the differing outcomes is
unresolved. Keep this experiment isolated from maintained builds.

### Repeat the matrix and ownership checks

Use the output of [the prototype build](#repeat-the-prototype) and two
fresh output directories. Load the tools from the shifted export so the
addresses and simulator watches match.

```sh
FIXTURES=tests/fixtures/conformance/rom-xsub
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/matrix.py" \
  --prototype "$OUT" --output "$MATRIX"
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/ownership.py" \
  --prototype "$OUT" --output "$OWNERSHIP"
```

For the separate RSX LIST diagnostic, use a fresh private copy of
`$OWNERSHIP/stale/protected` per trial. Insert `line {RSX LIST} A`
immediately after `line {B:STALE} A` in that copy's `test.exp`. From the
copy, with absolute paths, run the following once per binary. Set CPU
to either `$OUT/monitor/cpmsim/cpmsim` or `$OUT/observer/cpmsim/cpmsim`.
A zero process exit still requires checking the actual listing.

```sh
CPMSIM_ROM_START=DF00 PATH="$(dirname "$CPU")/srctools:$PATH" \
  expect test.exp "$CPU" STALE
```

## Recovering the native gateway

The [follow-up patch](../../tests/fixtures/conformance/rom-xsub/recovery.patch)
fixes the stale ceiling and mixed STAT MEM failures in a **private
cpmsim export**. The maintained D501h build and the IMSAI port are
unchanged. The results cover the pinned DRI XSUB binary. Other foreign
resident programs have not been qualified.

The [cold worker](../../src/system/pds-worker.mac) publishes the PDS
low address as the empty RSX chain's lower bound. The
[RSX finalizer](../../src/system/r3final.mac) hands the same field to
[RC_PUBLISH](../../src/system/r3comit.mac). It publishes the low address
of the packed chain, or the PDS low address on unload, and sets the
native gateway three bytes below that address. The lower bound remains
valid while XSUB temporarily reduces the COM ceiling.

On warm entry the revised worker clears the active flag and recovers
the native gateway from that bound. It checks the current public vectors,
the DRI jump and signature and the saved native BDOS target before
rebuilding page-zero scratch. When XSUB restores WBOOT, the two public
targets no longer describe the DRI pair. The next reconstruction retains
the native ceiling even if the BDOS jump still points into XSUB.
The worker grew from 1,685 to 1,712 bytes, leaving 80 bytes before
1E00h. The protected CCP remained 6,630 bytes. The ROM image hashes
matched the preceding experiment. The worker and STAT changed on disk.

### Recovery results

The [recovery checks](../../tests/fixtures/conformance/rom-xsub/recovery.py)
ran on the focused 332 KiB, focused 692 KiB and development 692 KiB
protected images, each with and without tracing. All five cases passed
on each disk set. The [run record](evidence/2026-12-15-cpmsim-rom/rom-xsub-recovery.json)
links the source, image components, scripts, traces and capacity logs
by hash. The [paired lifecycle record](evidence/2026-12-15-cpmsim-rom/rom-xsub-recovery-lifecycle.json)
also covers the normal RAM boot of each paired disk, original SUBMIT
and the separate native BATCHIO control.

- The original stale COM and RSX LIST script matched the previous
  diagnostic hashes. The inactive control, stale saved ceiling and
  stale data with a matching WBOOT all returned a normal empty list
  and two consistent 54,272-byte maps. Five additional pairs of fresh
  332 KiB replays also passed with unchanged disk contents.
- With TEST loaded, the same stale saved ceiling left TEST listed and
  callable. Both maps reported 52,736 bytes. Unload restored 54,272.
- With TEST and original XSUB together, the
  [mixed probe](../../tests/fixtures/conformance/rom-xsub/mixed.mac)
  checked the native lower bound, both DRI saved targets, live vectors,
  private ceiling and payload through C4FFh. It then cleared the worker
  scratch before warm boot. XSUB was rediscovered, the next record was
  rejected and STAT MEM reported the two allocations separately.
  TEST returned 5253h before, during and after XSUB. The submitted
  BATCH42 and FINAL completed, and MANUAL released XSUB.

| Default PDS state | Native gateway | Exclusive COM ceiling | Largest COM | First rejected |
| --- | --- | --- | ---: | ---: |
| No extensions | D506h | D506h | 54,272 | 54,400 |
| TEST alone | CF06h | CF06h | 52,736 | 52,864 |
| XSUB alone | D506h | CB00h | 51,712 | 51,840 |
| TEST and XSUB | CF06h | C500h | 50,176 | 50,304 |

The focused 332 KiB matrix repeated all 32 configurations. Each of
the 64 capacity checks matched the prior gateway bytes, COM limits
and stack margins. The four successful DRI installations and 28
early rejections also matched. These results leave 0621 open.

### Repeat the recovery experiment

Use the [prototype inputs](#repeat-the-prototype) and a fresh output
directory. Omit `--recovery` to reproduce the earlier experiment.

```sh
python3 -B tools/prototype_cpmsim_xsub.py --recovery \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --output "$OUT"
```

The lifecycle results are in `$OUT/rom-xsub.json` and the recovery
results in `$OUT/checks/recovery.json`. A passing run requires the
known nondefault installation failures to remain reproducible.

## Selective gateway alignment

The [alignment experiment](../../tests/fixtures/conformance/rom-xsub/alignment.patch)
moved only the 12 gateways ending in 46h down by 64 bytes. Original
DRI XSUB installed, ran BATCH42 and FINAL, accepted MANUAL and released
in **16 of 32** settings on the focused 332 KiB protected image. The
[profile results](evidence/2026-12-15-cpmsim-rom/rom-xsub-alignment.json)
compare each with the earlier unpadded run. This remains a private
cpmsim export. The maintained D501h result for 0621 is unchanged.

| Original low byte | Settings | Experimental low byte | XSUB installations | COM records lost |
| --- | ---: | --- | ---: | ---: |
| 06h | 4 | 06h | 4 | 0 |
| 46h | 12 | 06h | 12 | 0 |
| 86h | 4 | 86h | 0 | 0 |
| C6h | 12 | C6h | 0 | 0 |

The [runner](../../tests/fixtures/conformance/rom-xsub/alignment.py)
checked both the bare and TEST-loaded boundaries for every setting.
All 64 retained their maximum COM size, first rejected record, jump
target and stack margins. The 16 remaining failures reached the
original rejection at 0179h. The [paired lifecycle results](evidence/2026-12-15-cpmsim-rom/rom-xsub-alignment-lifecycle.json)
cover the default owners on focused 332 KiB, focused 692 KiB and
development 692 KiB disks. The recovery cases passed on all three.

### Space and ownership

Cold boot, warm reconstruction and RSX publication apply the same rule
after subtracting the three gateway bytes. The PDS and native RSX
boundaries stay fixed. With HISTORY and MCL off and VAR at 128 bytes,
PDS starts at D549h. TEST occupies CF49h–D548h. STAT MEM shows the
64 bytes at CF09h–CF48h separately from the jump at CF06h–CF08h.
With XSUB active it also shows C500h–CF05h as the DRI reservation.

Each of the 12 moved settings ran an empty list, a missing module,
TEST load, XSUB, release and TEST unload on both protected and RAM
boots. The checks compared the complete maps, TEST service result
before, during and after XSUB, queue and cache changes, and the final
empty list. The protected observer also checked each transient entry
and warm vector.

The aligned empty jump occupies offsets 957–959 in the 1,024-byte
manager window. Loading the manager overwrote it and suppressed the
empty list. The experimental loader reinstalls the jump after consuming
the relocation bitmap. A build check requires all three bytes to fall
inside that bitmap. The loader now uses all 1,000 bytes allowed before
the private frame and binding. The commit overlay uses 1,011 of 1,012
bytes. The PDS worker uses 1,726 of 1,792 bytes. The protected ROM
image hash stayed the same.

### Failed first load

Replacing the manager during a first load could still suppress the
missing-module error. The experiment temporarily routes BDOS through
the existing jump at the end of the manager window. Successful
publication installs the new gateway. On failure, the old tail remains
visible at 0006h until warm reconstruction or a successful retry.
For example, the caller entering at D506h sees D546h after failure.
The next ordinary command sees D506h again.

The [direct caller](../../tests/fixtures/conformance/rom-xsub/retry.mac)
saved the original operand outside the mutable request. It required
Function 177 to return FFh for MISSING, measured the operand change,
printed via BDOS and immediately retried with TEST. After success it
returned directly for [warm reconstruction](173%20z80pack%20SUBMIT%20and%20XSUB%20Qualification.md)
before calling the service. The [retry matrix](evidence/2026-12-15-cpmsim-rom/rom-xsub-load-retry.json)
found a 64-byte increase on exactly the 12 moved settings and zero
change on the other 20. All 32 retries, subsequent service checks and
unloads passed. A caller using 0006h as its current memory ceiling
can still observe the discrepancy.

### Repeat the alignment experiment

Use the [prototype inputs](#repeat-the-prototype) and a fresh output
directory. The second command runs the [immediate retry check](../../tests/fixtures/conformance/rom-xsub/load_retry.py)
against the same export.

```sh
python3 -B tools/prototype_cpmsim_xsub.py --alignment \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --output "$OUT"
PYTHONPATH="$OUT/source/tools" python3 -B tests/fixtures/conformance/rom-xsub/load_retry.py \
  --prototype "$OUT" --output "$OUT/load-retry"
```

The records are `$OUT/rom-xsub.json`, `$OUT/checks/alignment.json`
and `$OUT/load-retry/load-retry.json`. The retry check deliberately
requires the observed discrepancy in this export.

## Returning from a failed first load

The [restoration patch](../../tests/fixtures/conformance/rom-xsub/restore.patch)
keeps 0006h unchanged throughout a failed first load. Once the cache
worker has been staged, the empty-chain path pushes one additional
return address on the private transaction stack. This points to offset
004Dh in the page-aligned worker. The assembler checks the offset.
A successful load returns directly through this routine without
changing the newly published gateway.

On failure the worker uses the manager stack operand to find the
three-byte BDOS jump at the end of the manager window. When that
address ends in 46h, it copies the jump to 06h on the same page and
returns the original error. The destination comes from the native
manager because 0006h can point into XSUB. An early error before
staging has no extra return address and leaves the initial jump
repair in place. A nonempty native chain keeps its existing path.

The loader still occupies 1,000 bytes and the commit overlay 1,011.
The scratch worker grew from 2,865 to 2,886 of 3,072 bytes. Its
4,096-byte disk image retained the same size. The reference to the
manager stack operand moved from RSXLOAD.BIN to R3CACHE.RSX and
still resolves to D741h in live RAM. All 866 overlay references
resolved. The protected ROM hash stayed the same.

### Return and retry checks

The [retry runner](../../tests/fixtures/conformance/rom-xsub/load_retry.py)
uses disposable disks for the focused 332 KiB profile matrix. The
[original caller](../../tests/fixtures/conformance/rom-xsub/retry.mac)
is compared with its previous program hash, entry vectors and trace.
Its console output distinguishes the value at return from the one
seen after a subsequent warm boot.

The [stronger caller](../../tests/fixtures/conformance/rom-xsub/restore.mac)
checks FFh, the operand at 0006h and all three jump bytes before
making another BDOS call. It then prints through BDOS and retries
with TEST from A0 in the same transient. Successful publication
returns directly for warm reconstruction before SVCTEST checks 5253h.

- The missing case requests MISSING with an empty chain.
- The rejection case requests B0 explicitly. A copy of TEST.RSX has
  one changed payload byte and the original checksum. The caller
  checks that byte in transaction scratch to distinguish rejection
  after reading the module from failure to open it.
- With DRI XSUB active the caller compares both the public hook and
  saved native jump. It returns without loading TEST. The next input
  and release must still follow the original DRI sequence.

The [paired lifecycle record](evidence/2026-12-15-cpmsim-rom/rom-xsub-restore-lifecycle.json)
and [recovery and alignment record](evidence/2026-12-15-cpmsim-rom/rom-xsub-restore.json)
cover the default owners on all three disk sets and the 32-setting
matrix on the focused 332 KiB disk. All 15 recovery cases passed.
The 64 COM boundaries and 16 successful DRI installations match the
previous experiment. All 12 moved configurations kept their aligned
addresses on the failed-load warm path. For example, the D506h case
now enters WBOOT with D506h and returns to the next command at D506h.

The [direct return results](evidence/2026-12-15-cpmsim-rom/rom-xsub-restore-retry.json)
show the unchanged original probe reporting a stable address in all
32 configurations. Its binary and trace hashes matched the previous
record in each case. The trace samples command boundaries, so only
the in-program test can distinguish a temporary change on return.

| Check on the focused 332 KiB disk | Missing module | Rejected module |
| --- | ---: | ---: |
| Immediate retry, protected boot | 32/32 | 32/32 |
| Immediate retry, traced protected boot | 32/32 | 32/32 |
| Immediate retry, paired RAM boot | 32/32 | 32/32 |
| Failure with DRI XSUB active, traced protected boot | 16/16 | 16/16 |

### Repeat the restoration experiment

Use the [prototype inputs](#repeat-the-prototype) with a new output
directory. The driver runs both matrices. Use `--alignment` instead
to reproduce the earlier failure.

```sh
python3 -B tools/prototype_cpmsim_xsub.py --restore \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --output "$OUT"
```

The three records are `$OUT/rom-xsub.json`,
`$OUT/checks/alignment.json` and `$OUT/load-retry/load-retry.json`.

## Failed second RSX loads

With TEST already loaded, both a missing module and a rejected HELLO
left the TEST service callable **before the next warm boot**. This
exercises restoration of the disk-free resolver on an existing chain.
The checks used the unchanged private `--restore` export.

The [caller](../../tests/fixtures/conformance/rom-xsub/chain.mac)
looks up TEST through Function 182 and calls its service for 5253h.
It requests a second load through Function 177 and requires FFh. It
checks the generation, public jump, native head, allocation boundary
and private ceiling before looking up TEST afresh and calling it
again. Only then does it print a success marker and return. These
checks use the addresses and TEST entry offsets of this export.

The rejection fixture changes one payload byte of HELLO.RSX on a
disposable B0 disk. It requests HELLO there explicitly and checks
the changed byte in transaction scratch. Reusing the name TEST would
allow a duplicate load to succeed without opening the file.

### Chain results

The [failure matrix](../../tests/fixtures/conformance/rom-xsub/chain.py)
ran each failure on fresh protected, traced protected and paired RAM
boots. After warm boot, SVCTEST again returned 5253h, STAT MEM matched
the entire pre-failure map and RSX LIST showed only TEST. Unloading
TEST removed the service and restored the bare map. On each boot type
the final A disk matched the corresponding clean load and unload.

| Disk set | PDS settings | Missing | Rejected | Intact HELLO |
| --- | ---: | ---: | ---: | ---: |
| Focused 332 KiB | 32 | 96/96 | 96/96 | 32/32 |
| Focused 692 KiB | 5 | 15/15 | 15/15 | 5/5 |
| Development 692 KiB | 5 | 15/15 | 15/15 | 5/5 |

The [failure record](evidence/2026-12-15-cpmsim-rom/rom-xsub-chain.json)
includes separate control and failure hashes. The 692 KiB samples
were 000, 001, 200, 201 and 313, covering all four original gateway
endings, the default and both PDS extremes.

The [positive control](../../tests/fixtures/conformance/rom-xsub/chain_control.py)
sent the same B0 request with intact HELLO on traced protected boots.
[All 42 appends](evidence/2026-12-15-cpmsim-rom/rom-xsub-chain-control.json)
succeeded. TEST and HELLO both returned 5253h through their respective
service interfaces. Their combined allocation was 2,816 bytes. Removing
HELLO left TEST callable in 1,536 bytes. Removing TEST restored the
bare gateway. For example, profile 001 went from D506h to CF06h to
CA06h and back through CF06h to D506h.

The [mixed check](../../tests/fixtures/conformance/rom-xsub/chain_xsub.py)
repeated both failures with TEST and original DRI XSUB active on the
focused 332 KiB traced image. [All 32 checks](evidence/2026-12-15-cpmsim-rom/rom-xsub-chain-active.json)
passed across the 16 settings that accept XSUB. The public hook and
saved native gateway survived. The caller and the following SVCTEST
both reached TEST. MANUAL released XSUB, leaving TEST callable until
unload. The disk check allowed only the retired submit queue and TEST
cache in previously free space.

### Repeat the chain checks

Use a completed [restoration export](#repeat-the-restoration-experiment)
and fresh result directories. The runners check the image identities
against the recorded export. They use its tools and simulator binaries.

```sh
FIXTURES=tests/fixtures/conformance/rom-xsub
for check in chain chain_control chain_xsub
do
  PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/$check.py" \
    --prototype "$OUT" --output "$OUT/$check" || break
done
```

The records are `chain/chain.json`, `chain_control/chain-control.json`
and `chain_xsub/chain-xsub.json` under `$OUT`.

## Exhausting the cache names during a second load

With TEST in slot 00, four unrelated A0 files were renamed from
`.SAV` to `$RSX01.RSC` through `$RSX04.RSC`. Each two-record file
held its own slot number and the near-match signature `BCPMRSC0`.
The disk had room for another cache. Only the five names were occupied.

The [caller](../../tests/fixtures/conformance/rom-xsub/cache_slots.mac)
requested B0 HELLO twice on the same boot. With all names in use,
Function 177 returned FFh. The caller verified the generation, head,
allocation boundary, private ceiling and public jump before the next
BDOS call. Function 182 resolved TEST and its service returned 5253h
before and after the request. The caller saves the gateway separately
because the manager writes its workspace ceiling into request word +16.

The [runner](../../tests/fixtures/conformance/rom-xsub/cache_slots.py)
compared the whole A disk at each step. It was byte-identical at
capacity, after rejection and after the service, listing and memory
checks. Renaming just slot 04 back to `.SAV` freed that name. The
same request then installed HELLO in slot 04 with B0 in the source
field. On success the caller [returns directly to the CCP](173%20z80pack%20SUBMIT%20and%20XSUB%20Qualification.md)
for warm reconstruction. Both services then returned 5253h.

Unloading HELLO and TEST in turn changed only the user byte of each
retired entry to E5h. TEST remained callable after HELLO left. The
bare memory map returned after TEST left. The runner restored the
other three filenames and independently extracted all four user files
with cpmtools. All 1,024 bytes matched.

[All 288 sessions](evidence/2026-12-16-cpmsim-rom/rom-xsub-cache-slots.json)
used the same APPEND binary. Each of the three disk sets ran 32 PDS
settings on protected ROM, traced ROM and paired RAM. The 96 observed
gateway sequences matched the expected allocations. Minimum free
stack space was 44 bytes for the loader and 12 each for the system
and BDOS. This private experiment leaves maintained D501h coverage
unchanged.

### Repeat the full cache check

Use a completed [restoration export](#repeat-the-restoration-experiment)
and a fresh output directory.

```sh
FIXTURES=tests/fixtures/conformance/rom-xsub
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/cache_slots.py" \
  --prototype "$OUT" --output "$OUT/cache_slots"
```

The report is `$OUT/cache_slots/cache-slots.json`.

### Cache exhaustion inside a DRI XSUB job

On the private 332 KiB restoration build, [all 16 compatible settings](evidence/2026-12-16-cpmsim-rom/rom-xsub-cache-slots-xsub.json)
finished the submitted job and returned control to the keyboard.
Twelve of these settings used a 64-byte alignment gap.

The [runner](../../tests/fixtures/conformance/rom-xsub/cache_slots_xsub.py)
filled the same four names after loading TEST. It ran the
[direct caller](../../tests/fixtures/conformance/rom-xsub/chain.mac)
immediately after original DRI XSUB installed. The caller requested
an intact B0 HELLO. Function 177 returned FFh and TEST returned 5253h
before and after the request, within that transient. The caller checked
the generation, provider address, allocation boundary, public jump,
private ceiling and saved native gateway.

Function 10 then consumed `BATCH42` from the job. Its final command
ran and the queue was gone. TEST still answered. A second Function 10
call waited for `MANUAL` from the console. The trace showed WBOOT
returning to its native address first. The next transient used the
native TEST gateway. The memory map matched the one before submission.

While all five names were occupied, the only changes on A were a
retired `$$$.SUB` entry and its six counted records in reverse order.
The disk stayed byte-identical from job completion through console
release. Renaming the user file in slot 04 changed three extension
bytes. The native retry reused the queue's directory entry and block
for HELLO's six cache records. From that point through the final
unload and filename restoration, every disk checkpoint matched the
native control. All four user files matched their original contents.
The loader, system and BDOS had at least 44, 12 and 12 bytes of stack
space left respectively.

Use the same restoration export and the committed native results.

```sh
FIXTURES=tests/fixtures/conformance/rom-xsub
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/cache_slots_xsub.py" \
  --prototype "$OUT" --output "$OUT/cache_slots_xsub"
```

The report is `$OUT/cache_slots_xsub/cache-slots-xsub.json`. Only
the rejected append took place during the job. The successful retry
followed release of XSUB. Requirement 0621 remains open on D501h.

## Removing TEST before HELLO

The [reverse removal check](../../tests/fixtures/conformance/rom-xsub/chain_remove.py)
loads TEST from A0, appends HELLO from B0, then removes TEST first.
Each change returns to the CCP for warm reconstruction. Function 182
must report a clean TEST lookup miss in both A and the request status
byte, return zero in HL and clear a deliberately nonzero service
pointer. A generic lookup error would fail this check. HELLO still
prints its message and returns 5253h through Function 198.

[All 288 runs](evidence/2026-12-15-cpmsim-rom/rom-xsub-chain-remove.json)
passed on the private restoration export. Each of the focused 332 KiB,
focused 692 KiB and development 692 KiB disk sets ran all 32 PDS
settings in protected, traced protected and paired RAM modes. The
protected and traced sessions agreed on initial and final media,
intermediate cache snapshots and stack margins. Minimum free stack
space was 44 bytes for the loader and 12 each for the system and BDOS.

For profile 001 the jump followed this sequence. The same 64-byte
alignment gap remained separate from the native allocation throughout.

| State | Gateway | Loaded RSX bytes | Largest COM |
| --- | --- | ---: | ---: |
| Bare | D506h | 0 | 54,272 |
| TEST | CF06h | 1,536 | 52,736 |
| TEST and HELLO | CA06h | 2,816 | 51,456 |
| HELLO | CC06h | 2,304 | 51,968 |
| Bare again | D506h | 0 | 54,272 |

Removing TEST returns 512 bytes. HELLO retains its own 1,280 bytes
and the shared 1,024-byte manager window until it unloads. The traced
boot checks the public BDOS and WBOOT vectors and the private ceiling
at every transient entry, plus the vectors at warm boot. Each mode
checks complete STAT MEM maps with both providers, with HELLO alone
and after the final unload.

### Cache retirement

The runner takes A disk snapshots at command prompts on each
disposable boot. It reconstructs the expected two cache entries and
their records independently from the carriers, including the footer
page charge, source drive and user, slot, and header and full-carrier CRCs.
Both caches must occupy previously free blocks. The complete image
must then change by exactly one directory byte per unload.

- Removing TEST marks `$$RSX00.RSC` deleted and leaves the HELLO cache
  in slot 01 byte-for-byte intact.
- Removing HELLO marks `$$RSX01.RSC` deleted. The final directory has
  no live cache entries. The retired records remain in free space.

### Repeat the reverse removal check

Use a completed [restoration export](#repeat-the-restoration-experiment)
and a fresh output directory.

```sh
PYTHONPATH="$OUT/source/tools" python3 -B tests/fixtures/conformance/rom-xsub/chain_remove.py \
  --prototype "$OUT" --output "$OUT/chain_remove"
```

The runner writes `$OUT/chain_remove/chain-remove.json`.

## Removing the B0 source after loading

The [reverse removal runner](../../tests/fixtures/conformance/rom-xsub/chain_remove.py)
also tests whether HELLO survives losing its source file. On a disposable
B disk it changes the greeting to `Hello from B0 HELLO!` and recomputes the
BRSX payload checksum. A0 keeps the original HELLO.RSX. Both files
offer Function 198 and return 5253h, so the greeting identifies which
code actually ran.

The probe deletes B0 HELLO.RSX through Function 19, checks that
Function 15 cannot reopen it and returns to the CCP. The test calls
HELLO at three points.

- With both providers loaded and both source files present.
- After the deletion and warm boot, while TEST remains loaded.
- After unloading TEST and reconstructing HELLO alone.

The [source deletion results](evidence/2026-12-15-cpmsim-rom/rom-xsub-chain-source.json)
cover all 32 PDS settings on each of the three private restoration
images in protected, traced protected and paired RAM modes. All 288
runs returned the B0 greeting and 5253h at all three points. The
traced sessions checked the two additional transient entries and warm
boots against the unchanged two-provider gateway.

The B disk changed by one byte, the HELLO directory entry's user
number from 00h to E5h. It stayed deleted through final cleanup.
The entire A disk matched its pre-deletion snapshot, including the
marked B0 payload in slot 01. Unloading TEST and then HELLO retired
one cache entry at a time and restored the original memory map.
These results cover ordinary file deletion with an intact A0 cache.
The freed B0 records were neither erased nor reused.

### Repeat the source deletion check

Use a completed [restoration export](#repeat-the-restoration-experiment)
and a fresh output directory.

```sh
PYTHONPATH="$OUT/source/tools" python3 -B tests/fixtures/conformance/rom-xsub/chain_remove.py \
  --source-loss --prototype "$OUT" --output "$OUT/chain_source"
```

The runner writes `$OUT/chain_source/chain-source.json`.

## Retrying an unload with a missing cache

On the private restoration export, removing TEST requires the cache
for HELLO, the provider that will remain. The
[retry check](../../tests/fixtures/conformance/rom-xsub/chain_remove.py)
deletes the marked B0 source as above. It then uses Function 23 to
rename `$$RSX01.RSC` to `$$RSX01.TMP` on the disposable A disk.
The original A0 HELLO.RSX remains available throughout.

[All 288 runs](evidence/2026-12-16-cpmsim-rom/rom-xsub-chain-retry.json)
passed across the 32 PDS settings, three disk sets and three boot modes.
The following sequence took place within each boot.

1. `RSX UNLOAD TEST` reported `RSX module or profile error`.
   After warm boot, RSX LIST and STAT MEM matched the original
   two-provider output byte for byte. SVCTEST found TEST and returned
   5253h. Function 198 printed the B0 greeting and returned 5253h.
2. Only the three extension bytes differed on A after the rename,
   immediately after rejection and after the service and memory checks.
   The B0 source stayed deleted. Restoring the cache name reproduced
   the complete two-provider A disk image.
3. The same unload command then succeeded. Function 182 reported
   TEST absent and HELLO still printed the B0 greeting. Removing
   HELLO restored the bare map. Both cache entries retired in order.

Minimum free stack space on protected boots was 44 bytes for the
loader and 12 each for the system and BDOS. The original reverse
removal and source deletion controls also passed again on 576 boots.
Their command output, gateway traces, stack margins and disk hashes
matched the earlier records.

### Before warm boot

A [direct caller](../../tests/fixtures/conformance/rom-xsub/cache_return.mac)
replaces the first unload command on the focused 332 KiB traced image.
It asks Function 177 to unload TEST and requires FFh on return.
Before another BDOS call, it compares the generation, chain head,
allocation boundary, private ceiling, public operand and three gateway
bytes with their saved values. The caller saves the operand separately
because [the manager](../../src/system/r3entry.mac) can lower the
workspace ceiling in the request at offset 16.

The caller resolves TEST again through Function 182, checks that
the service pointer is unchanged and calls both providers within the
same transient. Both must return 5253h and HELLO must print the B0
greeting before and after the failed request. The
[traced runner](../../tests/fixtures/conformance/rom-xsub/cache_return.py)
checks that no intervening warm boot occurred. It then verifies the
successful retry and cleanup. [All 32 settings](evidence/2026-12-16-cpmsim-rom/rom-xsub-cache-return.json)
passed. These probes use the private export's native addresses with
no active XSUB hook.

### Rejected unload during a DRI XSUB batch

The [batch runner](../../tests/fixtures/conformance/rom-xsub/cache_xsub.py)
places B:REJECT between B:XSUB and B:IN42 in the submitted commands.
This leaves an input request and a final marker pending when Function
177 tries to remove TEST. The marked B0 source is already deleted
and the A0 cache for HELLO has the TMP extension.

[All 16 compatible PDS settings](evidence/2026-12-16-cpmsim-rom/rom-xsub-cache-xsub.json)
passed on the private 332 KiB traced restoration image. The caller
received FFh. Before its next BDOS call it checked the chain head,
generation, allocation boundary and ceiling, the page-zero jumps and
saved hook fields, the three bytes at the public entry and the native
gateway jump. Both services returned 5253h on each side of the request.
HELLO printed the marked B0 greeting both times.

XSUB then supplied BATCH42 to IN42 and the final marker ran. After
the queue emptied, both services still worked. A second IN42 waited
for MANUAL at the console. The trace showed WBOOT returning to F1A7h
while CALL 5 still pointed into XSUB. The next transient entered
through the original two-provider gateway. STAT MEM accounted for
the release of the 2,566-byte XSUB reservation.

Only the deleted `$$$.SUB` directory entry and six records in a
previously free block could change on A during submission. The
runner checked the six commands in reverse order. The disk stayed
unchanged through release and the subsequent service checks.
Restoring the cache name changed three bytes. The retry removed
TEST, Function 182 confirmed its absence, and HELLO still returned
the marked greeting. Removing HELLO restored the bare memory map.
Each unload retired one cache entry. The B0 source stayed deleted.

Minimum free stack space was 44 bytes for the loader and 12 each for
the system and BDOS. The 32 native controls also passed again with
unchanged gateway traces, console output, stack margins and disk
hashes. Successful chain changes took place only after XSUB released
control.

### Repeat the missing cache checks

Use a completed [restoration export](#repeat-the-restoration-experiment)
and fresh output directories.

```sh
FIXTURES=tests/fixtures/conformance/rom-xsub
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/chain_remove.py" \
  --cache-retry --prototype "$OUT" --output "$OUT/chain_retry"
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/cache_return.py" \
  --prototype "$OUT" --output "$OUT/cache_return"
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/cache_xsub.py" \
  --prototype "$OUT" --output "$OUT/cache_xsub"
```

The runners write `chain_retry/chain-retry.json`,
`cache_return/cache-return.json` and `cache_xsub/cache-xsub.json`
under `$OUT`.

## Retrying an unload with a damaged HELLO cache

On the private restoration export, the [record editor](../../tests/fixtures/conformance/rom-xsub/cache_swap.mac)
opens A0:`$$RSX01.RSC` after the marked B0 source has been deleted.
It swaps the first two letters of the greeting in the sixth 128-byte
record, closes the file, reopens it and reads back the changed bytes.
The repair command checks for the swapped pair and reverses the edit.

Only bytes 672 and 673 of the cache file change, counting from zero.
The swap preserves HELLO's additive payload checksum and the
four-record header CRC of 4EE9h. The CRC over all five carrier records
changes from 6C27h to 84DEh. The stored value remains 6C27h. This
exercises the final comparison in [the cache reader](../../src/system/r3cache.mac)
with a readable file and an intact header.

[All 288 command runs](evidence/2026-12-16-cpmsim-rom/rom-xsub-chain-corrupt.json)
passed across the three disk sets, 32 PDS settings and protected,
traced protected and paired RAM boots. RSX UNLOAD TEST reported a
module or profile error. The listing and memory map remained identical
to the initial two-provider reports. TEST returned 5253h and HELLO
printed the original B0 greeting and returned 5253h. The damaged
disk stayed unchanged through the failed request and the service checks.

The repair reproduced the entire two-provider A disk. Retrying removed
TEST and left HELLO callable. Function 182 confirmed TEST was absent.
The two successful unloads each retired one cache entry, and the
final memory map matched the bare system. The B0 source stayed deleted.
The minimum free stack margins were 44 bytes for the loader and 12
each for the system and BDOS.

On the focused 332 KiB image, [32 direct callers](evidence/2026-12-16-cpmsim-rom/rom-xsub-cache-return-corrupt.json)
and [16 batches with DRI XSUB](evidence/2026-12-16-cpmsim-rom/rom-xsub-cache-xsub-corrupt.json)
also passed. Function 177 returned FFh with the chain and gateways
intact. Both providers worked before warm boot. XSUB delivered BATCH42
and later accepted MANUAL from the console. The only extra disk changes
in these batches were the retired submission and its six records.
The repair and successful unloads followed release of the hook.

The 48 missing-cache controls passed again with matching gateway
traces, disk hashes and stack margins. The revised checker also
accepted all 288 saved command sessions from the missing-cache run.

### Repeat the damaged cache checks

Start with a completed [restoration export](#repeat-the-restoration-experiment)
and fresh output directories.

```sh
FIXTURES=tests/fixtures/conformance/rom-xsub
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/chain_remove.py" \
  --cache-corrupt --prototype "$OUT" --output "$OUT/chain_corrupt"
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/cache_return.py" \
  --cache-corrupt --prototype "$OUT" --output "$OUT/return_corrupt"
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/cache_xsub.py" \
  --cache-corrupt --prototype "$OUT" --output "$OUT/xsub_corrupt"
```

The reports are `chain-corrupt.json`, `cache-return-corrupt.json`
and `cache-xsub-corrupt.json` in the respective output directories.

## Distinguishing header and full cache CRC failures

On the private restoration export, the manager rejected a damaged
HELLO header **before requesting the payload record**. This matters
because the full CRC also covers the header. The error message and
the return code alone cannot identify which comparison failed.

The [editor](../../tests/fixtures/conformance/rom-xsub/cache_swap.mac)
changes one zero byte to 01h in unused space at carrier offset 416
(cache file offset 544). It closes and reopens the file to verify the
edit. The cache descriptor, both stored CRCs and the HELLO payload stay
intact. The B0 source remains deleted throughout.

[All 288 command runs](evidence/2026-12-16-cpmsim-rom/rom-xsub-chain-header.json)
passed across the three disk sets, 32 PDS settings and three boot modes.
The rejected TEST unload preserved the two-provider listing, memory
map and both services. Restoring the one byte reproduced the entire
two-provider A disk. The retry removed TEST, HELLO returned its
marked greeting, and the final unload restored the bare memory map.
Minimum free stack space on protected boots was 44 bytes for the
loader and 12 each for the system and BDOS.

### Which comparison failed

The [trace runner](../../tests/fixtures/conformance/rom-xsub/cache_trace.py)
uses a separate guarded simulator on the focused 332 KiB image.
Its [observer](../../tests/fixtures/conformance/rom-xsub/cache_trace.h)
tracks Function 177 from CALL 5 through return to the caller. It logs
the manager's BDOS sequential reads of `$$RSX01.RSC`, derives the
relocated worker base from the DISKCALL return address and records
the CRC operands and the next instruction after each conditional
jump. These are logical record requests. Physical sector transfers
can include adjacent records.

[All 48 pairs of traces](evidence/2026-12-16-cpmsim-rom/rom-xsub-cache-trace.json)
matched the following sequences. Each pair used separate boots for
header damage and payload damage. Record 0 is the cache descriptor,
records 1 through 4 are the carrier header and record 5 is the payload.

| Cache state | HELLO records requested | Computed and expected CRC | Branch in the cache reader | Function 177 |
|---|---|---|---|---|
| Damaged header | 0–4 once | 33D8h vs 4EE9h | POP2BAD at +022Eh | FFh |
| Damaged greeting | 0–4 twice, then 5 | Header matched twice, full 84DEh vs 6C27h | POPBAD at +022Fh | FFh |
| Repaired after either failure | 0–4 twice, then 5 | Header 4EE9h and full 6C27h matched | Continued at +01DBh | 00h |

Both providers answered before warm boot on all 32 native settings
and 16 settings with DRI XSUB. The pending input reached IN42, and
the XSUB cases retried only after release. The payload controls
reproduced the earlier gateway traces, disk hashes and stack margins.

### Repeat the header and CRC branch checks

Use a completed [restoration export](#repeat-the-restoration-experiment)
and the same original qualification simulator. Start with fresh
output directories.

```sh
FIXTURES=tests/fixtures/conformance/rom-xsub
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/chain_remove.py" \
  --cache-header --prototype "$OUT" --output "$OUT/chain_header"
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/cache_trace.py" \
  --prototype "$OUT" --simulator "$GUARD/z80pack/cpmsim/cpmsim" \
  --output "$OUT/cache_crc"
```

The runners write `chain_header/chain-header.json` and
`cache_crc/cache-trace.json` under `$OUT`.

## Premature EOF after a valid HELLO header

On the private restoration export, the RSX manager rejected the
unload of TEST when HELLO's cache ended immediately after its header.
Both providers remained callable. Restoring the file length allowed
the same unload to succeed.

The [length probe](../../tests/fixtures/conformance/rom-xsub/cache_eof.mac)
opens A0:`$$RSX01.RSC` after deletion of the marked B0 source. It
changes the FCB record count from six to five, clears the clean bit
in S2 and calls Close. It reopens the file and reads records 4 and 5
sequentially. The last header record succeeds and the payload request
returns 01h. The repair reverses the count change and reads back the
greeting. Only the directory record count changes on disk. The cache
descriptor, allocation and payload bytes remain intact.

[All 288 command runs](evidence/2026-12-16-cpmsim-rom/rom-xsub-chain-eof.json)
passed on three disk sets across 32 PDS settings and three boot modes.
The rejected unload preserved the shortened disk, both services,
the listing and the memory map. Repair reproduced the two-provider
A disk byte for byte. On retry TEST disappeared, HELLO returned its
marked greeting and each successful unload retired one cache entry.
Minimum free stack space on protected boots was 44 bytes for the
loader and 12 each for the system and BDOS.

### Distinguishing EOF from a CRC mismatch

[The focused traces](evidence/2026-12-16-cpmsim-rom/rom-xsub-cache-trace-eof.json)
cover 32 native settings and 16 settings with original DRI XSUB on
the 332 KiB image. Each setting used separate boots for premature
EOF, header damage and payload damage.

1. Both header passes matched 4EE9h. The manager requested record 5
   and BDOS Function 20 returned 01h. The observer captured A at
   the return to DISKCALL and again at READERR.
2. The cache worker tested CACHED, found 01h and branched to BAD
   at +0230h. It skipped the full CRC comparison and the short
   source file padding path. Function 177 returned FFh.
3. Both services answered before warm boot. In the XSUB runs,
   BATCH42 and MANUAL reached IN42 in order. The test released
   the hook before restoring the length and retrying.
4. After repair the same read returned 00h, the full CRC matched
   6C27h and Function 177 returned 00h.

The 96 CRC controls reproduced the earlier gateway traces, disk
hashes and stack margins. A damaged header stopped before record 5.
A damaged greeting produced a successful read followed by a full
CRC mismatch.

### Repeat the EOF checks

Use a completed [restoration export](#repeat-the-restoration-experiment),
the original qualification simulator and fresh output directories.

```sh
FIXTURES=tests/fixtures/conformance/rom-xsub
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/chain_remove.py" \
  --cache-eof --prototype "$OUT" --output "$OUT/chain_eof"
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/cache_trace.py" \
  --cache-eof --prototype "$OUT" --simulator "$GUARD/z80pack/cpmsim/cpmsim" \
  --output "$OUT/cache_eof"
```

The reports are `chain_eof/chain-eof.json` and
`cache_eof/cache-trace-eof.json` under `$OUT`.

## Validating the departing TEST allocation

The private restoration build checks the header of the provider it
is about to remove. A bad TEST header stopped removal before the
manager copied TEST's allocation size or read HELLO's cache.

The [disk cache tests](../../tools/test_rsx_disk_cache.py) exercise
this rule with an isolated manager. On cpmsim the
[record editor](../../tests/fixtures/conformance/rom-xsub/cache_swap.mac)
changes byte 142 of A0:`$$RSX00.RSC`, counting from zero. This is
the low byte of the allocation word at offset 14 in TEST's carrier
header. Including the footer page, TEST occupies 0200h bytes.
Changing the low byte to 01h leaves a claim of 0201h. The descriptor,
stored CRCs, program and HELLO cache stay intact.

[All 288 command runs](evidence/2026-12-16-cpmsim-rom/rom-xsub-chain-departing.json)
passed on three disk sets, 32 PDS settings and three boot modes.
After rejection the two-provider listing, memory map and both service
results matched their initial values. Only the one edited byte
differed on A. Restoring it reproduced the original two-provider
disk. The retry removed TEST, Function 182 confirmed its absence and
HELLO returned the marked B0 greeting. Removing HELLO restored the
bare map. The minimum free stack margins on protected boots were
44 bytes for the loader and 12 each for the system and BDOS.

### Where removal stopped

The [observer](../../tests/fixtures/conformance/rom-xsub/cache_trace.h)
distinguishes slots 00 and 01. It locates the relocated
[removal coordinator](../../src/system/r3drop.mac) from the return
address of NEXT, checks the jump and call targets and records the
allocation in DE at the call to RD_PUTDE. It stops tracking that
scan after rejection or the allocation call because another helper
can reuse the same addresses.

[All 48 focused checks](evidence/2026-12-16-cpmsim-rom/rom-xsub-cache-trace-departing.json)
on the 332 KiB image produced the same sequence.

1. The manager read TEST records 0 through 4. The computed header
   CRC was 9318h and the saved value was 7C99h. The cache worker took
   POP2BAD at +022Eh. The coordinator jumped to RD_BAD at +038Eh
   before RD_HEADER or the allocation call. Function 177 returned FFh.
2. Both services answered before warm boot. All 16 XSUB settings
   also preserved submitted and manual input. The batch checks
   released XSUB before retrying.
3. After repair, the header CRC matched 7C99h. The coordinator took
   the path through RD_HEADER at the call site +0154h, then supplied
   0200h for TEST and 0500h for HELLO. It reconstructed HELLO from
   its cache and read TEST's descriptor again during cleanup.
   It never requested TEST record 5. Function 177 returned 00h.

The three HELLO controls per setting repeated the header, payload
and EOF failures on separate boots. All 144 controls retained the
earlier gateway traces, disk hashes and stack margins.

### Repeat the departing provider checks

Use a completed [restoration export](#repeat-the-restoration-experiment),
the original qualification simulator and fresh output directories.

```sh
FIXTURES=tests/fixtures/conformance/rom-xsub
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/chain_remove.py" \
  --departing-header --prototype "$OUT" --output "$OUT/chain_departing"
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/cache_trace.py" \
  --departing-header --prototype "$OUT" --simulator "$GUARD/z80pack/cpmsim/cpmsim" \
  --output "$OUT/cache_departing"
```

The reports are `chain_departing/chain-departing.json` and
`cache_departing/cache-trace-departing.json` under `$OUT`.

## Preserving an occupied cache name

On the private restoration build, a user file named `$$RSX00.RSC`
survived both loads and both removals in
[all 288 runs](evidence/2026-12-16-cpmsim-rom/rom-xsub-chain-occupied.json).
The [fixture](../../tests/fixtures/conformance/rom-xsub/chain_remove.py)
placed two records in A0 before boot. Byte 6 was zero, the correct
slot number. Bytes 10 through 17 contained `BCPMRSC0`, differing
from the [cache worker's signature](../../src/system/r3cache.mac)
only in the last byte. This tests whether cleanup distinguishes a
close match from a file it owns.

| After command | Slot 00 | Slot 01 | Slot 02 |
| --- | --- | --- | --- |
| Before boot | User file | Free | Free |
| `RSX LOAD TEST` | User file | TEST | Free |
| `B:APPEND` | User file | TEST | HELLO |
| `B:DROPFILE` | User file | TEST | HELLO |
| `RSX UNLOAD TEST` | User file | Free | HELLO |
| `RSX UNLOAD HELLO` | User file | Free | Free |

The descriptor checks distinguish source drive from slot number.
TEST retained A0 in slot 01 and HELLO retained B0 in slot 02.
After deletion of the B0 source and removal of TEST, HELLO still
returned the marked B0 greeting. Each unload changed only the user
byte of its own directory entry to E5h. Whole-disk comparisons
covered the user file at each stage. A final cpmtools extraction
also recovered all 256 original bytes.

Each disk set ran 32 PDS settings on protected ROM, observed ROM
and paired RAM. All 96 observed gateway traces and all protected
stack margins matched the earlier [source deletion runs](#removing-the-b0-source-after-loading)
with slot 00 free. Minimum spare stack space was 44 bytes in the
loader and 12 bytes each for the system and BDOS.

### Repeat the occupied cache check

Use a completed [restoration export](#repeat-the-restoration-experiment)
and a fresh output directory.

```sh
FIXTURES=tests/fixtures/conformance/rom-xsub
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/chain_remove.py" \
  --occupied-cache --prototype "$OUT" --output "$OUT/chain_occupied"
```

The report is `$OUT/chain_occupied/chain-occupied.json`.

## One changed byte in the HELLO cache

On the private 332 KiB restoration build, Function 177 refused to
unload TEST when HELLO's cached greeting differed by one bit.
TEST and HELLO both returned 5253h before the next warm boot.
Restoring one 128-byte record let the same session unload TEST,
call HELLO again and then remove HELLO.

The [runner](../../tests/fixtures/conformance/rom-xsub/cache_payload.py)
loads TEST and a marked B0 copy of HELLO, then deletes that B0
source. While the CCP waits, the host changes the final exclamation
mark in the cached greeting from 21h to 20h. It leaves the original
A0 HELLO.RSX and the cache directory entry alone.

| Check | Observed value |
| --- | --- |
| Offset in the 640-byte carrier, counting from zero | 563 |
| Offset in the six-record cache file, counting from zero | 691 |
| Raw byte offset on the focused 332 KiB A disk | 195,763 |
| Stored CRC and original carrier CRC | 6C27h |
| Changed carrier CRC | FD28h |

The host locates the greeting in the raw image, then independently
checks the directory allocation and sector mapping. The descriptor
and all four carrier header records must be intact. This edit changes
both the additive payload checksum and the full carrier CRC. The
test establishes the rejection and recovery behavior. It cannot
identify which comparison rejected the file.

In each native session the [caller](../../tests/fixtures/conformance/rom-xsub/cache_return.mac)
requires FFh from the unload and checks the resident state and
gateway immediately. It resolves TEST again at the same service
address and calls both providers. The marked greeting proves the
resident HELLO survived. The whole A disk must match the damaged
image after rejection and after the follow-up call.

The DRI XSUB job makes the same request just after installation.
XSUB still delivers BATCH42 and releases the console for MANUAL.
Repair takes place after release. The runner accounts separately
for the deleted submission entry and the six counted records.
Every other A byte must match the native run at the corresponding
stage. B retains the source deletion throughout.

### Results and reproduction

The same runner passed with two revisions of the test helpers.
Each used the same protected ROM, observer and original DRI utilities.

| Helper revision | Native PDS settings | XSUB settings |
| --- | ---: | ---: |
| [c68a078b](evidence/2026-12-17-cpmsim-rom/rom-xsub-payload-c68a078b.json) | 32/32 | 16/16 |
| [12979a1e](evidence/2026-12-17-cpmsim-rom/rom-xsub-payload-12979a1e.json) | 32/32 | 16/16 |

All corresponding A checkpoints matched. The XSUB caller binaries
differ between the two helper revisions, affecting the B image and
the entry trace. The records retain their individual input hashes.
Free stack space was 44 loader and 12 BDOS bytes throughout. The
system stack had 20 bytes free in native sessions and 12 under XSUB.
These private runs leave maintained D501h coverage unchanged.

Use a completed [restoration export](#repeat-the-restoration-experiment)
and a fresh output directory.

```sh
FIXTURES=tests/fixtures/conformance/rom-xsub
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/cache_payload.py" \
  --prototype "$OUT" --output "$OUT/cache_payload"
```

The runner writes `cache_payload/cache-payload.json` under `$OUT`.

## HELLO recovery with slot 00 occupied

An unrelated A0 file named `$$RSX00.RSC` survived loading, a
rejected unload, repair and both successful unloads. Its 256 bytes
include a zero in the slot field and the near-match signature
`BCPMRSC0`. The [runner](../../tests/fixtures/conformance/rom-xsub/cache_occupied.py)
checks that the manager skips this name while keeping the source
drive distinct from the cache slot.

| Checkpoint | Slot 00 | Slot 01 | Slot 02 |
| --- | --- | --- | --- |
| Before load | User file | Free | Free |
| TEST loaded | User file | TEST from A0 | Free |
| HELLO appended and B0 source deleted | User file | TEST from A0 | HELLO from B0 |
| TEST unload rejected | User file | TEST from A0 | Damaged HELLO cache |
| After repair and retry | User file | Free | HELLO from B0 |
| HELLO unloaded | User file | Free | Free |

The [same one-bit edit](#one-changed-byte-in-the-hello-cache)
now lands at raw offset 194,995. The carrier offset stays at 563.
The stored CRC remains 6C27h and the changed carrier gives FD28h.
Function 177 returned FFh. Both services returned 5253h before warm
boot. Restoring the original record allowed removal of TEST and
then HELLO. Under DRI XSUB the job finished and the console returned
before the host restored the record.

The native checks reconstruct the complete cache descriptors,
allocations and data records. Each successful unload may change
only its own directory user byte. The job checks compare against
the native disk checkpoints after accounting for the submission
entry and its six records. Each run independently extracts the
user file with cpmtools before boot and after shutdown.

| Helper revision | Native | DRI XSUB |
| --- | ---: | ---: |
| [c68a078b](evidence/2026-12-17-cpmsim-rom/rom-xsub-occupied-payload-c68a078b.json) | 32/32 | 16/16 |
| [12979a1e](evidence/2026-12-17-cpmsim-rom/rom-xsub-occupied-payload-12979a1e.json) | 32/32 | 16/16 |

An independent comparison of 992 A snapshots found no changes to
the user file or its directory entry. The 96 free-slot controls
also passed again. Within each helper revision, the gateway traces,
B disks and stack margins matched those controls. Free stack space
was 44 loader and 12 BDOS bytes, with 20 system bytes for native
runs and 12 for XSUB. These checks use the private 332 KiB build.

### Repeat the occupied-slot recovery checks

Use the [restoration export](#repeat-the-restoration-experiment)
and the control that matches the test helpers. The merged 1.x
helpers use `12979a1e`. For the earlier local helpers, set
`REV=c68a078b`. The runner checks helper hashes before booting.

```sh
FIXTURES=tests/fixtures/conformance/rom-xsub
EVIDENCE=docs/engineering/evidence/2026-12-17-cpmsim-rom
REV=12979a1e
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/cache_occupied.py" \
  --prototype "$OUT" --baseline "$EVIDENCE/rom-xsub-payload-$REV.json" \
  --output "$OUT/cache_occupied"
```

The runner writes `cache_occupied/cache-occupied.json` under `$OUT`.

## Recovery across nonconsecutive cache slots

With unrelated user files in slots 00 and 02, TEST took 01 and
HELLO took 03. Slot 04 remained available. A damaged HELLO record
blocked removal of TEST. Both services still returned 5253h before
warm boot. Once the original record was restored, removing TEST
left the marked B0 HELLO callable even though its source was gone.
Removing HELLO then retired only its own cache entry.

The [runner](../../tests/fixtures/conformance/rom-xsub/cache_gaps.py)
repeated this sequence for all six nonconsecutive pairs possible
with five slots. In those six layouts, unrelated files occupied
every other name. The 01/03 pair therefore ran both with and without
a spare name. Slot numbers are independent of the source drives,
which remained A0 for TEST and B0 for HELLO.

| User slots before loading | TEST | HELLO | Spare after loading |
| --- | --- | --- | --- |
| 00, 02 | 01 | 03 | 04 |
| 01, 03, 04 | 00 | 02 | None |
| 01, 02, 04 | 00 | 03 | None |
| 01, 02, 03 | 00 | 04 | None |
| 00, 02, 04 | 01 | 03 | None |
| 00, 02, 03 | 01 | 04 | None |
| 00, 01, 03 | 02 | 04 | None |

Each unrelated file carries its own slot number, the near-match
signature `BCPMRSC0` and distinct data in both 128-byte records.
The runner resolves the directory entries and allocation blocks
from the configured disk. It checks the complete 32-byte entries
and both data records in every saved A image, including the final
disk. An independent check read the cache descriptors and user
records across 6,944 snapshots. All 19,840 user-file comparisons
matched.

| Helper revision | Native runs | DRI XSUB runs |
| --- | ---: | ---: |
| [c68a078b](evidence/2026-12-17-cpmsim-rom/rom-xsub-cache-gaps-c68a078b.json) | 224/224 | 112/112 |
| [12979a1e](evidence/2026-12-17-cpmsim-rom/rom-xsub-cache-gaps-12979a1e.json) | 224/224 | 112/112 |

All 672 sessions on the private 332 KiB restoration build passed.
The earlier 96 slot-00 controls also reproduced their gateway
traces, disk hashes and stack margins. The maintained D501h
compatibility totals are unchanged.

### Repeat the nonconsecutive slot checks

Use the [occupied-slot inputs](#repeat-the-occupied-slot-recovery-checks)
and a fresh output directory. Use `REV=c68a078b` with the earlier
local helpers.

```sh
FIXTURES=tests/fixtures/conformance/rom-xsub
EVIDENCE=docs/engineering/evidence/2026-12-17-cpmsim-rom
REV=12979a1e
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/cache_gaps.py" \
  --prototype "$OUT" --baseline "$EVIDENCE/rom-xsub-payload-$REV.json" \
  --output "$OUT/cache_gaps"
```

The runner writes `cache-gaps.json` and one directory for each
layout. Each digit names an occupied slot, so `02` means 00 and 02.
Each directory retains `cache-occupied.json`, transcripts, traces
and disk snapshots. The summary hashes each family's sorted JSON
results after omitting transcript hashes because the simulator
prints elapsed times.

## Reusing a retired TEST slot

TEST reclaimed its original A0 cache name twice while HELLO stayed
in a higher slot. The disk and the live chain told different parts
of the story. Both reloads reproduced the entire original two-provider
disk byte for byte. Each time, `RSX LIST` showed HELLO first and
TEST second, in the order the surviving providers had been loaded.

The [runner](../../tests/fixtures/conformance/rom-xsub/cache_reuse.py)
loads TEST from A0, appends a distinct HELLO from B0 and deletes
the B0 source. After the first TEST removal, Function 182 can no
longer find TEST. Function 198 still prints the marked B0 greeting
and returns 5253h. The A0 copy of HELLO has a different greeting.

1. Reload TEST and call both services. Remove TEST again. The A
   disk must match the first HELLO-only image and the marked
   HELLO must still answer.
2. Reload TEST a second time and call both services. Remove HELLO
   first. Only the user byte of its cache entry may change to E5h.
   TEST must still return 5253h. Remove TEST, check the empty list
   and verify the complete memory map.

The ten fully occupied layouts cover every lower TEST and higher
HELLO pair in slots 00 through 04. Two more layouts leave spare
names available. Pair 01/03 leaves 04 free and pair 01/02 leaves
03 and 04 free. Each layout ran all 32 PDS profiles with native
gateway ownership on the private 332 KiB restoration build.

| Helper revision | Sessions | TEST reloads |
| --- | ---: | ---: |
| [c68a078b](evidence/2026-12-17-cpmsim-rom/rom-xsub-cache-reuse-c68a078b.json) | 384/384 | 768/768 |
| [12979a1e](evidence/2026-12-17-cpmsim-rom/rom-xsub-cache-reuse-12979a1e.json) | 384/384 | 768/768 |

Both helper revisions produced identical per-layout results after
excluding transcript timing. The minimum free stack space was 44
bytes for the loader, 12 for the system and 12 for BDOS. A separate
directory and allocation check across 9,984 A snapshots confirmed
all 27,456 user-file comparisons. In the eight layouts with earlier
controls, all seven comparable A and B disk hashes matched in each
of 512 sessions. No XSUB hook was active during these reloads.

### Repeat the slot reuse checks

Use the [restoration export](#repeat-the-restoration-experiment)
and a fresh output directory. Use `REV=c68a078b` for the earlier
local helpers.

```sh
FIXTURES=tests/fixtures/conformance/rom-xsub
EVIDENCE=docs/engineering/evidence/2026-12-17-cpmsim-rom
REV=12979a1e
PYTHONPATH="$OUT/source/tools" python3 -B "$FIXTURES/cache_reuse.py" \
  --prototype "$OUT" --baseline "$EVIDENCE/rom-xsub-payload-$REV.json" \
  --output "$OUT/cache_reuse"
```

The runner writes `cache-reuse.json` and one `result.json` per
layout and profile. Each layout key lists the slots occupied by
unrelated user files. Its digest covers the sorted JSON results
keyed by profile, excluding the transcript hashes.

## RSX cache regression baseline

**Phase 1 closed on 17 December 2026.** The private cpmsim investigation
ends with the [slot reuse results](#reusing-a-retired-test-slot).
The existing matrices and their evidence remain available for diagnosis.
There is no scheduled expansion to more slot permutations or to repeated
reloads after XSUB release.

The [regression runner](../../tests/fixtures/conformance/rom-xsub/cache_regression.py)
replays six existing sessions using the [332 KiB restoration export](#repeat-the-restoration-experiment).
It selects the control records for the installed probe revision.
Both the earlier local helpers (`c68a078b`) and the merged helpers
(`12979a1e`) passed all six sessions at closure.

| Sessions | PDS profile | What must survive |
| --- | --- | --- |
| [full](#cache-exhaustion-inside-a-dri-xsub-job) | 200 | Refuse an append when all names are taken, finish the job, release the console and retry after freeing one name. Preserve all four user files. |
| [missing, missing-job](#retrying-an-unload-with-a-missing-cache) | 200 | Keep both services callable when HELLO's cache is hidden. Restore the file and complete removal, including after a submitted job. |
| [damaged, damaged-job](#hello-recovery-with-slot-00-occupied) | 001 | Reject the damaged payload, retain the user file in slot 00 and recover after repair, including with the 64-byte alignment gap and XSUB. |
| [reuse](#reusing-a-retired-test-slot) | 200 | Reclaim slot 00 twice while HELLO uses 04. Preserve all three intervening files, provider order and the surviving service in either removal order. |

Run the following from the repository root with the completed private
export in `OUT` and a fresh output directory.

```sh
PYTHONPATH="$OUT/source/tools" python3 -B tests/fixtures/conformance/rom-xsub/cache_regression.py \
  --prototype "$OUT" --output "$OUT/cache_regression"
```

Expect six PASS lines and a zero exit status. The runner checks the
guest responses, gateway traces and media using the original fixtures.
For the first five sessions it also compares the saved per-profile
results, excluding transcript hashes because the simulator prints elapsed
time. The reuse fixture checks the disk and service sequence directly.

Reopen this investigation for a reproducible failure or a concrete
change to cache allocation, validation, removal or gateway recovery.
Use the affected full checks above when needed. The private export
is pinned to its original image. A changed system needs evidence
from its own build before it can claim the same results.

## Direct CCP return without WBOOT

On 17 December 2026 Phase 2 closed 0027, 0503 and 0509 on the
focused 332 KiB, focused 692 KiB and development 692 KiB disk sets.
The [run record](evidence/2026-12-17-cpmsim-rom/rom-ret.json) extends
the [media ledger](#logged-media-replacement). Only those three rows
changed. The 11 returning groups ran again on each protected image.
Each resulting card file matched its 14 December digest. The remaining
controlled results are cumulative across campaigns.

| Required case | Evidence on each disk set |
| --- | --- |
| 0027 | ENTRYTST /0027, a one-record COM and a full-size COM returned to the protected continuation. |
| 0503 | CCPTEST /0028 and the full-size return recovered the caller's prompt. CCPTEST /0002 ran after recovery. |
| 0509 | RET bypassed page zero and WBOOT. JP 0 used the temporary hook. BDOS Function 0 bypassed the hook. Both warm exits reached BIOS WBOOT. |

### How the call survives a full TPA

The paired cpmsim [gateway](../../src/system/gateway.mac) calls
0100h from DF19h in ROM. Its return word DF1Ch is above the entire
transient area. The paired RAM continuation is D5ECh. The continuation
clears carry before entering the [BIOS loader](../../src/platform/z80pack/biosplat.inc).
Cold and warm starts set carry. The loader preserves this distinction
while fetching the [reloader](../../src/platform/trs80m4/ccprelod.mac)
into the finished program's space.

On RET, Function 37 with a zero mask invalidates the hardware selection
while preserving logged and read-only drives. After reconstructing the
CPXs and CCP, the reloader restores page zero, sets DMA to 0080h and
publishes the current drive. CCP_RESTART restores the caller's drive
and user before command input. Boot still uses the full drive mask and
SYS_WBOOT with Function 13. The ROM retains 448 spare bytes. The
reloader occupies 927 of 932 bytes. The standalone RAM system tracks
and other platform builds retain their original return convention.

### What the trace proves

Each disk set passed ten observed direct returns across default and
current-only lookup, including two runs of the 54,272-byte XRET.COM.
It switched from B0 to C7, marked C read-only, changed DMA to 0200h
and redirected both page-zero jump operands. It set carry at D4FEh
and executed RET at D4FFh, the last available byte. The trace saw
0140h and 014Bh in the jump operands on return, restored vectors and
DMA at CCP entry, then B0 at input. The login and read-only masks
were 0007h and 0004h. The [observer](../../tools/cpmsim_exit_trace.h)
checks the stack transition and rejects page zero, the WBOOT vector
or body, SYS_WBOOT, Function 13 or a nonempty Function 37 mask from
the continuation through the prompt.

Stock protected and observed runs agreed on disk contents and stack
margins. The paired RAM runs passed the same terminal checks. The
minimum free stack space in the protected termination sessions was
42 bytes for the loader, 12 for the system and 12 for BDOS. Capacity
checks still accepted 54,400, 54,272 and 53,376 bytes at minimum,
default and maximum PDS settings and rejected one more record at
each boundary. Programmed boot, CCP restart, write protection and
media replacement checks also passed on the three rebuilt sets.

### Repeat the direct return checks

Build all three [protected images and XIP receipts](CPMSIM-ROM-COVERAGE-1.x.md#reproduction)
from this revision. Use the same qualification simulator, its source tree,
the matching CCP listing and the CP/M 2.2 suite at
`a9a878fcd2e36698c7e856654a85847a004fdd20`. Choose a fresh output
directory. The [runner](../../tools/run_validation_rom_ret.py) rebuilds
both predecessor ledgers before crediting the new cases.

```sh
python3 -B tools/run_validation_rom_ret.py \
  --focused-332 "$FOCUSED_332" --focused-692 "$FOCUSED_692" \
  --development-692 "$DEVELOPMENT_692" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --ccp-listing "$BUILD/ccp/ccp.lst" --output "$OUT"
```

Expect 273 returning passes and 154 controlled passes by default.
The combined ledger has 156 controlled passes, including 0493 and
0494 with `PATH $$`. This is Standard cpmsim evidence only.

## DRI XSUB on the paired compatibility build

On 17 December 2026 the unmodified Digital Research XSUB passed
requirement **0621** on the 332 KiB focused, 692 KiB focused and
692 KiB development sets. The [Phase 3 record](evidence/2026-12-17-cpmsim-rom/rom-xsub.json)
adds just 0621 to each [Phase 2 ledger](#direct-ccp-return-without-wboot).
The [compatibility builder](../../tools/build_cpmsim_compat.py) uses
the current Standard sources. It selects D506h in a separate target
tree, leaving the ordinary D501h build and other machines unchanged.

| Standard cpmsim with HISTORY 192, MCL and VAR off | Default A0 fallback | With 0493 and 0494 from `PATH $$` |
| --- | ---: | ---: |
| D501h direct return | 427 / 430 | 429 / 430 |
| D506h direct return and original DRI XSUB | 428 / 430 | 430 / 430 |

The [runner](../../tools/run_validation_rom_xsub.py) repeats the 11
returning groups, direct-return tests and both search policies on the
new images. The 273 returning results matched the saved card files for
each set. Controlled results from earlier campaigns retain their original
evidence. The combined total uses 157 controlled passes and spans two
lookup policies. With the default policy, B0 and A1 can still find
commands in A0. The combined count covers required cases only. It
does not certify the 28 profile-required cases, a release or another port.

### What ran on the guest

1. DRI SUBMIT queued five records. The original XSUB installer read
   06h at 0006h and installed WBOOT at CB2Fh and BDOS at CB06h.
   Its RET reached the protected continuation. The trace distinguished
   actual BIOS warm boots from direct returns.
2. IN42 requested buffered input through BDOS Function 10. It received
   a count of seven and the bytes `BATCH42` without keyboard input.
   The next command printed `FINAL`. The deleted queue retained the
   expected records in reverse order. Native BATCHIO and ordinary DRI
   SUBMIT ran separately as controls.
3. STAT MEM identified the live XSUB reservation. A 51,712-byte COM
   fit below CB00h and the next record was rejected. A later IN42 waited
   for the keyboard and accepted the six bytes `MANUAL`. XSUB restored
   WBOOT before BDOS. The worker recovered D506h, the 54,272-byte COM
   ran again and the next record was rejected.
4. Protected, observed protected and paired RAM boots agreed on the
   visible sequence. The five recovery checks on each protected set
   covered stale scratch, an existing TEST service and reconstruction
   with TEST and XSUB active together. The mixed probe deliberately
   erased the saved scratch and executed JP 0. Its warm-boot notice
   remains required. Ordinary RET produces no such notice.

Programmed boot, CCP restart, protection and media replacement checks
also passed on the three rebuilt sets.

### Placement and limits

The compatibility build moves the RAM gateway, HISTORY, RSX boundary,
system and BDOS up five bytes. Disk and BIOS RAM origins stay fixed.
The protected ROM still starts at DF00h with 453 bytes spare. Its
CCP carrier uses 6,630 of 6,656 bytes and its PDS worker uses 1,726 of
1,792 bytes. The private guard watches the relocated stacks. The
ordinary build reproduced the Phase 2 ROM and both focused 332 KiB
boot disks byte for byte.

On each command reconstruction the [PDS worker](../../src/system/pds-worker.mac)
recovers the native gateway from the current RSX boundary. It recognizes
the DRI signature, saved BDOS target and paired live vectors before
reserving the full resident page range. The [CCP](../../src/ccp/ccp.mac)
reinstalls the live pair after reconstruction. The [RSX manager](../../src/system/r3entry.mac)
and [cache worker](../../src/system/r3cache.mac) restore the empty
gateway if the first load fails.

| D506h profile before alignment | Settings | Published low byte | Original XSUB |
| --- | ---: | --- | --- |
| 06h | 4 | 06h | Pass |
| 46h | 12 | 06h | Pass |
| 86h | 4 | 86h | Installer rejects |
| C6h | 12 | C6h | Installer rejects |

The 332 KiB matrix checked all 32 settings with and without TEST,
including the largest complete COM and the first rejected record.
The 64-byte adjustment fits inside an incomplete record in the 46h
settings. All 12 also ran the failed-load, service, XSUB and unload
sequence on protected and RAM boots. Lowering 86h or C6h to 06h
would cost one full record. The build preserves those capacities.
All 16 incompatible settings reached the original diagnostic at
0179h. In particular, both the minimum and maximum owner settings
are incompatible with original DRI XSUB.

### Reproduce Phase 3

Start with the [qualification simulator](CPMSIM-ROM-COVERAGE-1.x.md#reproduction),
its source tree and the same CP/M 2.2 suite at
`a9a878fcd2e36698c7e856654a85847a004fdd20`. Choose an unused output
directory. Run from the repository root.

```sh
python3 -B tools/build_cpmsim_compat.py \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" \
  --suite "$SUITE" --output "$OUT"
```

The paired media are in `$OUT/source/build/{pair,pair692,full692}`.
The results directory contains `rom-xsub.json`, `default/cards.tsv`
and `cards.tsv`. To repeat the tests on the same images, choose a
new results directory and run the staged copy.

```sh
python3 -B "$OUT/source/tools/run_validation_rom_xsub.py" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" \
  --suite "$SUITE" --output "$OUT/recheck"
```

## Current-only command lookup at boot

On 17 December 2026 the paired D506h build passed the two remaining
lookup checks, 0493 and 0494, before any successful PATH edit. This
[Phase 4 record](evidence/2026-12-17-cpmsim-rom/rom-current-only.json)
covers the 332 KiB focused, 692 KiB focused and 692 KiB development sets
with HISTORY 192, MCL and VAR off.

| D506h boot policy | Returning | Controlled | Cumulative baseline |
| --- | ---: | ---: | ---: |
| Current drive/user, then A0 | 273 | 155 | 428 / 430 |
| Current drive/user only | 273 | 157 | 430 / 430 |

The [runner](../../tools/run_validation_rom_xsub.py) repeated all 11
returning groups on each protected disk set, the three termination paths,
command lookup, DRI XSUB, recovery, media changes and device tests.
The total includes controlled observations from earlier campaigns.
It does not represent a fresh run of every controlled case. The
[accounting check](../../tools/rom_current_only.py) reconstructs the
Phase 3 ledgers, advances only 0493 and 0494 from the A0 control, then
checks all 627 rows against the earlier combined ledger. No profile
observations enter the baseline count.

### Using the two settings

The ordinary D501h build and the D506h builder without an option
retain A0 fallback. With `--current-only`, an unqualified COM command
searches just the current drive and user. On B0, use `A:PATH` to
display the policy on A0. From A0, `PATH /A A0` adds fallback,
`PATH /D A0` removes it and `PATH /DEFAULT` restores the build's boot
policy. Explicit drive selection keeps the caller's user number.

The CCP and PATH.COM use one assembly constant for the active length
of the default list. The live count remains zero until an explicit
edit. Keep each disk set's PATH.COM with its CCP. The two D506h policies
share a memory layout, so the address check alone cannot distinguish
their utilities. A cross-layout utility still refuses the edit.

The [lookup tests](../../tools/run_validation_rom_path.py) ran on
protected ROM with and without observation and on paired RAM. The
observer checked each Open, the command's entry context and the live
list before the next prompt. An A0-only command missed at B0, A1 and
B1. Enabling A0 found it at all three prompts. After `PATH /DEFAULT`
the B0 miss returned. Explicit C-drive lookups stayed on C.

On every paired set, comparing the two builds found one changed
byte in the CCP and three in PATH.COM, each changing 02h to 01h.
The ROM image and boot HEX were identical. The default bare COM
limit stayed at 54,272 bytes. The 32 configuration checks again found
16 working combinations with original DRI XSUB, with all 64 bare
and test-RSX capacity boundaries preserved. The regular D501h 332 KiB
control reproduced its previous CCP, PATH.COM, ROM and both boot disks
byte for byte.

### Profile observations

The pinned registry maps 28 additional requirements to selectable
profiles. Eight have direct checks here. These observations describe
this cpmsim configuration, including its declared lifecycle policy.

| Profile | Cases | Observation |
| --- | --- | --- |
| DRI-CCP-ECO | 0012, 0506 | One command with B:ALPHA.TXT and C:BETA.COM verified both 16-byte FCB prefixes at 005Ch and 006Ch, plus the counted tail. |
| DRI-CCP | 0478 | The editor accepted 127 characters. An extra Y left the displayed line, dispatched command and delivered tail unchanged. |
| DECLARED-CCP | 0508 | At that limit, Z delivered a 126-byte tail and C:NAME delivered 121 bytes, including the leading space. |
| CCP-LIFECYCLE | 0512 | From B0 the guest selected C7. RET, Function 0 and JP 0000h all led back to B0. DRI RET can leave the changed user active. |
| REMOVABLE-MEDIA | 0389 | The [directory checksum tests](#logged-media-replacement) repeated on ROM and RAM, including rejection, reset, last checked record, unchanged and equal-checksum controls. The 692 KiB sets also exercised a change outside the checked range. |
| IOBYTE-DEVICE | 0446 | The [device probe](../../tests/fixtures/conformance/rom-iofields.mac) exercised all 256 assignments with DMA at 0080h and 4000h, checking physical streams and port events. |
| BIOS-LIST | 0472 | For each assignment the guest called BIOS LISTST. TTY, CRT and cpmsim's always-ready LPT returned FFh. The unassigned route returned 00h. |

The other 20 profile cases were outside Phase 4. Ten concern
console and line editing (0069–0071, 0103–0104, 0125–0129), six concern
interactive errors (0154, 0246, 0283, 0314, 0354, 0385) and four require
exact diagnostic or resident-command presentation (0387, 0411, 0490,
0580). For example, the observed unknown command prints a question
mark without repeating the token, which differs from 0490.

### Reproduce Phase 4

Use the [Phase 3 prerequisites](#reproduce-phase-3) and a fresh output
directory. The builder stages both variants of the system and utility
for the selected policy in its own source tree.

```sh
python3 -B tools/build_cpmsim_compat.py --current-only \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" \
  --suite "$SUITE" --output "$OUT"
```

Under `$OUT/results`, compare `baseline-a0/cards.tsv` with
`default/cards.tsv`. The latter should match `cards.tsv` byte for byte.
The device, media, lookup and profile evidence is in
`rom-current-only.json`. For a fresh A0 control omit `--current-only`
and choose another output directory.

## Standard 1.4 profile comparison

On 17 December 2026 the [profile runner](../../tools/run_validation_rom_profiles.py)
initially compared the remaining 20 profile-specific propositions on the same three
D506h current-only builds. Eight matched the tested behavior and twelve
differed. Together with the [eight earlier checks](#profile-observations)
this accounts for all 28 selectable profile cases. The 430 baseline
requirements and their cumulative results are unchanged. These comparisons
do not imply adoption of an entire DRI profile.

The [comparison record](evidence/2026-12-17-cpmsim-rom/rom-profiles.json)
identifies the baseline by hash and stores the observed outcomes separately.
The runner accepts only the pinned suite, the expected 627-row ledger and
matching ROM, XIP, RAM and simulator inputs. Each experiment uses private
copies of the disks.

### Console and command behavior

The [guest probe](../../tests/fixtures/conformance/rom-fidelity.mac)
checks the counted bytes returned to the caller. The host compares the
full terminal transcript, printer output and calls crossing the BIOS
jump table. The tests repeat on unobserved ROM, observed ROM and RAM.

| Cases | Result | What the guest or operator saw |
| --- | --- | --- |
| 0069–0071 | Differ | After ABC, LF left five spaces to the next tab stop and CR left eight. DRI predicts eight and five. BEL and DEL each advanced the column. Backspace stopped at zero. |
| 0103 | Differ | Function 1 consumed Ctrl-P and changed printer echo. It returned the next ordinary byte. DRI returns 10h without toggling echo. |
| 0104 | Differ | One Q was returned and echoed. Standard called BIOS CONIN once under Function 1. DRI consumes the byte under Function 11 and reuses it. |
| 0125–0126 | Match | Function 10 consumed both Ctrl-P keys and returned LX. Only L went to LIST during line editing. |
| 0127 | Match at the terminal | Sending C1h in binary mode returned 41h. The cpmsim BIOS already supplied 41h to BDOS. This test cannot isolate BDOS masking on an eight-bit BIOS. |
| 0128 | Differ | Backspace emitted BS, space, BS. Ctrl-R emitted # and CR/LF, then redisplayed A without the two columns of prompt indentation. |
| 0129 | Match | Noninitial Ctrl-C stayed in the buffer between A and B, displayed as ^C and returned as 03h. |
| 0154 | Differ | On a four-drive build Function 14 returned FFh for P and Function 25 still reported D. No operator prompt intervened. |
| 0490 | Differ | NOMATCH produced a question mark without a second copy of the offending token. |
| 0580 | Differ | DIR C: identified the two visible files with a C0: prefix. DRI prints C: there. |

### Disk errors before and after transfer

Each set ran seven physical-error scenarios with Ignore and Ctrl-C,
for 42 combinations across the three sets. The [operator probe](../../tests/fixtures/conformance/rom-operator.mac)
requires a usable B0 prompt and an independent read after recovery.
The [host checks](../../tools/run_validation_rom_retry.py) require the
error to wait for input. Ignore must resume the caller and Ctrl-C must
abandon it. The controller must issue eleven unsuccessful attempts for
the affected operation. The BIOS reports 05h for reads or 06h for writes.

| Cases | Result | Observation |
| --- | --- | --- |
| 0246, 0354 | Match | Sequential read, random read and random write failures entered the operator path. Sequential access advanced CR on Ignore, random access left it on record zero. |
| 0283 | Match | A write blocked before transfer left the original record intact. If the controller reported failure after completing the transfer, the new bytes survived both responses. |
| 0314 | Match | Delete and Rename each failed while writing the first directory sector. The directory remained unchanged on both paths, including after restart. |
| 0385, 0387 | Differ | Read-only tests printed File R/O or Disk R/O and restarted without waiting for a response. DRI includes a drive-qualified prefix and waits for a key. |
| 0411 | Differ | The dialogue printed Bad Sector without the drive-qualified DRI prefix. |

The completed-write case needs the [private controller](../../tools/cpmsim_retry_controller.h).
It lets each write complete successfully on the disposable C disk and
only then reports status 06h. The whole image must match the original
except for precisely one 128-byte record of A5h. This is a controlled
ROM experiment. The six other scenarios also ran on unobserved ROM
and paired RAM using ordinary file and permission changes on private
media. An operator abort cannot promise rollback after a transfer.

The [protection controls](../../tools/run_validation_rom_protection.py)
repeat the file and disk rejections and verify successful writes when
only the file's read-only attribute changes.

### Reproduce the profile comparison

After [reproducing Phase 4](#reproduce-phase-4), use the same staged
source tree and a fresh output directory. The baseline JSON and its
sibling `default/cards.tsv` must come from that build.

```sh
python3 -B "$OUT/source/tools/run_validation_rom_profiles.py" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim" --suite "$SUITE" \
  --baseline "$OUT/results/rom-current-only.json" \
  --output "$OUT/comparison"
```

A successful comparison reproduces the recorded Standard behavior,
including known differences. The result is `rom-profiles.json`.

## Standard 1.4 XSUB and console results

On 17 December 2026 the D506h builds passed original DRI XSUB in
**32 of 32** persistent-data configurations. The current-only build
also matched six more console cases. The generic result remains
**430 of 430** cumulatively for that build with the default settings.

| Standard cpmsim build | Boot lookup | XSUB settings on 332 KiB | Generic requirements at default settings |
| --- | --- | ---: | ---: |
| [D506h with A0 fallback](evidence/2026-12-17-cpmsim-rom/rom-xsub-all.json) | Current DU then A0 | 32 / 32 | 428 / 430 |
| [D506h current-only](evidence/2026-12-17-cpmsim-rom/rom-current-only-all.json) | Current DU | 32 / 32 | 430 / 430 |

The ordinary D501h build retains its existing behavior. The two D506h
builds remain opt-in. These results cover the simulator and paired RAM
images. No other platform inherits the counts.

The protected CCP uses 6,647 of 6,656 bytes and the transient PDS
worker uses 1,788 of 1,792 bytes on each paired disk set. That leaves
nine bytes and four bytes respectively. These limits apply to the
packed modules. The default maximum COM remains 54,272 bytes.

### How XSUB keeps the last record

The installer checks for a public BDOS address ending in 06h. Four
configurations already supply it. Twelve use an otherwise unusable
64-byte fragment below the owner boundary. For the other sixteen,
permanent alignment would take one complete 128-byte record away
from every transient.

The [CCP](../../src/ccp/ccp.mac) now calls the
[transient worker](../../src/system/pds-worker.mac) before loading a
COM. For the 86h and C6h endings the worker copies the native jump
to xx06h only when the open file is named XSUB.COM, its first extent
reports six records and the public entry agrees with the native
ceiling. This is a name and size check. A renamed copy does not
qualify and another six-record XSUB.COM also sees the temporary entry.

On warm reconstruction the worker checks the public BDOS and WBOOT
targets, the resident signature and the saved jump. It reconnects the
resident jump at offset 2Ah to the native gateway by restoring the
low byte of its operand at 2Bh. The disk file stays intact. For
example, the all-off configuration goes from D5C6h to D506h for
installation, then runs through CB06h with a saved target of D5C6h.
Release restores D5C6h. A subsequent RSX operation can reuse the
temporary jump's storage.

The [matrix](../../tests/fixtures/conformance/rom-xsub/matrix.py)
checks the largest fitting COM and the next record with no RSX and
with TEST loaded in all 32 configurations. The 16 affected settings
also run a different six-record COM and a seven-record XSUB.COM.
Both must see the native gateway. The mixed runs check failed loads,
service calls, submitted BATCH42 input, release, manual input and
unload. The default configuration also runs on the focused and
development 692 KiB images.

### Console results and remaining differences

The [current-only comparison](evidence/2026-12-17-cpmsim-rom/rom-profiles-console.json)
records **14 matches and six differences** among the 20 cases
compared here. Eight earlier profile observations remain separate.
No profile case adds to the 430 generic requirements.

| Cases | Current-only behavior |
| --- | --- |
| 0069–0071 | LF resets the logical column. CR, BEL and DEL preserve it. The probe checks TAB, backspace at zero and after text, and wrap after 256 characters. |
| 0103 | Function 1 returns Ctrl-P without echo or a LIST state change. Function 10 can still toggle LIST. |
| 0104 | Function 11 reads Q once. Function 1 consumes and echoes that saved byte without a second BIOS read. |
| 0128 | Ctrl-R restores the starting indentation after correction. The buffered tests also check Ctrl-U and Ctrl-X. |

The generic character, buffered-input and flow-control tests run again
on each image. To queue a key without consuming it the flow fixture
polls BIOS CONST. The device fixture starts its TAB test with CR/LF
so both column policies start at zero. The separate fidelity probe
tests CR and LF independently.

Six optional differences remain observable. Standard returns FFh
for each absent drive E through P without prompting and preserves
the current drive and login vector (0154). Write protection returns
to the command prompt without a second operator response (0385).
The File R/O, Disk R/O and Bad Sector messages retain their short
form (0387, 0411). Unknown commands produce a question mark (0490)
and DIR shows the user number with the drive (0580). Applications
that parse DRI text or expect an interactive failure should account
for those differences.

To repeat the checks, follow the [Phase 4 build](#reproduce-phase-4)
and [profile comparison](#reproduce-the-profile-comparison) above.
For the A0 build omit `--current-only` and use a fresh directory.
The stored records have distinct names to preserve the original
Phase 3, Phase 4 and comparison results.
