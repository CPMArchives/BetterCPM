# BetterCP/M (Standard) 1.x protected CP/M 2.2 returning tests

On 14 December 2026 the [ROM runner](../../tools/run_validation_rom.py)
completed 11 groups on each of the three development images from
[the protected ROM campaign](CPMSIM-ROM-COVERAGE-1.x.md). The 332 KiB
focused disk and both 692 KiB disks gave **273 distinct required passes
per disk set** with zero reported failures or errors. The [controlled disk table checks](#controlled-disk-tables)
subsequently covered seven of the 157 outstanding baseline requirements.
Release scope is unchanged.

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

**280 of 430 required cases now have evidence.** The returning ledger above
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

## Next evidence

Next, exercise direct BIOS disk setup and selection (0449–0450) using
private media. Observe when I/O starts for configured and absent drives
without patching protected vectors. Keep console input, command launch,
termination, error and media-change evidence separate.
