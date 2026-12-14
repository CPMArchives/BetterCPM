# Cross-platform storage source audit — 5 December 2026

Scope: repository main at `68f54af8` (full identity and inspected-file hashes in
[the evidence manifest](evidence/2026-12-05-storage-audit/manifest.json)).
Audit plus shared requirements only; no executable source or shipped image changed.
The [shared contract and SQ-01–SQ-16 cases](Storage-Correctness.md) are the
acceptance authority for subsequent storage changes.

Follow-up: the [BIOS overflow correction and storage qualification](BIOS-Overflow-and-Storage-Qualification.md)
fixes the five-byte standalone blocker and records new runtime evidence. This
audit's original source identity and execution limits remain unchanged.

## Findings

No instance of the specific DRI HOME early-return defect was found in the
inspected active port paths. All eight adapters use `BIOHOME` in
`src/bios/bios.mac`: `BC=0` falls into `BIOSETTR`, which stores `BIO_TRACK`.
Platform builders retain that entry while replacing record-transfer routines
where appropriate. The immediate-write paths below do not implement DRI's
deferred-write state machine, HSTACT/HSTWRT, or UNACNT optimization. They do not
need those variables merely to resemble DRI's example.

This is a source finding, not runtime proof of every HOME/cache/media sequence.
The current release packages remain governed by their own exact evidence.

| Port / models | Active record and physical path | Audit result |
| --- | --- | --- |
| cpmsim / z80pack | `src/platform/z80pack/recordio.inc`: `BIOWRITE`, `ZR_WRITE`; `disk.mac`: `Z_TRANSFER` | 128-byte media use DMA directly. Larger sectors are read, patched at `BIO_QUART`, and immediately written. Failed staging read returns before write. Host command status returned. |
| TRS-80 Model 4 | Shared `src/bios/bios.mac`: `BIO_PREP`, `BIOWRITE`; `src/bios/disk.mac`: `DC_READ`, `DC_WRITE`, `DC_IO` | Full sector read before record replacement; immediate physical write. Bounded retry and encoding inversion preserve final error status. The standalone `m4disk.inc` diagnostics are not substituted for this production path. |
| TRS-80 Model II | Shared BIOS record path; `src/platform/trs80m2/physical.inc`: `M2_PHYS`; `transfer.inc`: `M2_XFER`, `M2_DONE`, `M2_ABORT` | Same read/modify/write design. Mixed release medium admits FM 128-byte and MFM 512-byte sectors. Controller/DMA completion checked; failed attempts return errors or retry with original address/buffer. |
| Altair / Tarbell | `src/platform/altair/recordio.inc`, `disk.mac`: `AD_READ`, `AD_WRITE`; `tarbell.inc`: `AL_TRANSFER` | Physical sectors are 128 bytes; no sibling-record deblocking or dirty cache. Transfer completion/status checked. |
| Cromemco / 4FDC | `src/platform/cromemco/recordio.inc`, `disk.mac`: `AD_READ`, `AD_WRITE`; `fdc.inc`: `CM_TRANSFER` | Physical sectors are 128 bytes; immediate controller transfer with status/timeout handling. |
| IMSAI Z80 / FIF | `src/platform/imsai/recordio.inc`, `disk.mac`: `ID_READ`, `ID_WRITE`; `fif.inc`: `IM_TRANSFER` | Physical sectors are 128 bytes; waits for FIF result, rejects invalid addresses and returns failure on exhausted retries/timeouts. |
| Kaypro II and IV | `src/platform/kaypro/recordio.inc`, `disk.mac`: `KD_READ`, `KD_WRITE`; `fdc.inc`: `KP_READ`, `KP_WRITE` | Each 512-byte sector is reread into `KP_BUF`; only the selected quarter is replaced before immediate write. Failed read prevents write. Write completion/status checked. II/IV differ in side count, not this logic. |
| RomWBW | `src/platform/romwbw/recordio.inc`, `disk.mac`: `WB_IO`, `WB_SECTOR` | Reads 512 bytes to HBIOS-allocated banked staging, copies one quarter, then immediately writes. Error checks precede dependent operations. Staging is reused storage, not a persistent valid/dirty cache. |

Source checks establish an intention to preserve sibling records and propagate
errors. They do not establish controller timing, device power-loss durability,
or successful recovery from every possible partial write. Immediate completion
means completion at the advertised lower interface, not persistence beyond all
host/device caches.

## Mapping, media and raw-access review

The shared `DC_RESET` in `src/bios/disk.mac` resets BDOS drive contexts through
Function 37. `src/bios/config.mac` commits admitted changes through that reset;
format entry also clears derived context. RomWBW `control.inc:WC_COMMIT`
publishes its validated binding then invokes Function 37. There is no pending
sector cache in these inspected adapters to flush before those operations today.
Adding write-back would require a flush precondition BEFORE publication; the
existing reset calls cannot serve as that flush.

RomWBW currently rejects aliases of already-bound units and supports only exact
whole-device hd512 geometry at base LBA zero. Nonzero slices, partition layouts,
FAT coherence and deferred-write reassignment are future acceptance work, not
current implemented coverage. Floppy aliases and out-of-band writes still require
the documented close/reset/relog discipline. No universal automatic replacement-
media detector or hot-swap guarantee was established by this audit.

The RSX command/module caches are not physical-sector write-back caches. A module
cache name is not evidence of deferred disk writes. Transient SYSGEN buffers also
need their own failure handling; they do not make the resident BIOS write-back.

## Qualification coverage and gaps

The existing test sources include useful narrower coverage:

- `tools/test_bios.py`: assembled shared HOME/SETTRK entry contract.
- `tools/test_bios_retry.py`: assembled retry/inversion with injected controller outcomes.
- `tools/test_bios_media_removal.py`: Model 4 uncached read after eject.
- `tools/test_imsai_adapter.py`: assembled resident adapter, bounds, missing,
  wrong-size and read-only images, plus whole-image comparisons.
- `tools/test_kaypro_disks.py`: independent disk image/record layout checks.
- `tools/test_romwbw_system.py` and `test_romwbw_four_drives.py`: guest/host
  content, bounds and drive mapping checks within their documented release scope.

These are test-source coverage observations; their names are not new execution
receipts. A cross-platform SQ-01–SQ-16 runtime matrix has not yet been executed.

| Case group | Source-review disposition across current ports | Runtime disposition in this audit |
| --- | --- | --- |
| SQ-01 HOME addressing | Track-zero assignment found in all eight adapters. | NOT RUN through every assembled adapter. |
| SQ-02/03 clean/dirty persistent sector cache | N/A: no persistent sector cache found in the inspected adapters. | N/A under the current design; reopen if caching is added. |
| SQ-04/05/16 deblocking and prerequisite failures | Read/modify/write paths inspected on cpmsim, Models II/4, Kaypro and RomWBW. Sibling portions N/A for 128-byte physical ports. | NOT RUN as the full size/map/failure matrix. |
| SQ-06/15 errors and bounds | Controller/HBIOS/host status paths inspected. | Fresh Altair and Cromemco physical-driver suites PASS narrower cases; other ports NOT RUN here. |
| SQ-07 dirty transition failure | N/A for current write-through adapters. | N/A until deferred writes exist. |
| SQ-08/09/10/11 mapping, warm boot, media and raw access | Existing reset paths and limitations identified above. | NOT RUN as the new combined scenarios. |
| SQ-12 FAT range coordination | No integrated FAT provider qualified here. | N/A to current port promise; future integration gate. |
| SQ-13 unallocated-run optimization | N/A: that optimization not found in inspected adapters. | N/A until implemented. |
| SQ-14 banked/concurrent ownership | RomWBW has banked sector staging; others have their documented DMA paths. No concurrent-client support inferred. | NOT RUN for the new bank-boundary/reconstruction matrix; concurrency N/A until supported. |

## Checks executed on this source revision

Fresh private-media physical-driver probes were assembled from this checkout:

- Altair: `python3 tools/test_altair_hardware.py --simulator ../BetterCPM-altair/build/altair-offline-emulator/altairsim/altairsim --output build/storage-audit/altair`
- Cromemco: `python3 tools/test_cromemco_hardware.py --simulator ../BetterCPM-cromemco/build/cromemco-offline-emulator/cromemcosim/cromemcosim --output build/storage-audit/cromemco`

Both PASS: cold boot, upper RAM, console, A–D I/O, whole-image integrity,
invalid addresses, missing/wrong-size/read-only media. They exercise the actual
physical drivers in standalone probes, not the full resident BIOS HOME path.
Exact receipts and tool identities accompany the evidence manifest.

Attempted `python3 tools/build_bios.py` with the default local assembler.
Assembly reported zero errors, but its standalone size guard rejected 762 bytes
against a 757-byte region (5 bytes over); it did not publish a BIOS binary.
Consequently `test_bios.py` was not run on a newly built artifact. This is an
existing unmodified-input build-path blocker, not a demonstrated storage/HOME
defect or evidence that all platform release builders fail. Resolve separately
before using that standalone fixture for new runtime sign-off.

## Required follow-up

Execute the missing applicable SQ cases when modifying each storage backend;
banked caching/slices must not be accepted using the old narrower receipts.
First add a reusable direct-BIOS fixture for track-zero addressing and
partial-sector read failure, then a deferred-write transition/failure fixture
when that facility exists. The specification now defines inputs and outcomes;
this documentation change does not implement those new test harnesses.

The second supplied [RC2014 discussion](https://comp.os.cpm.narkive.com/CGBShy1c/rc2014-and-cp-m)
was also reviewed for broader platform implications. It highlights host serial
terminals, standalone terminal boards and printing terminals as distinct user
configurations. BetterCP/M console qualification should distinguish stream-only
operation, screen capabilities, keyboard behavior and serial setup instead of
assuming every RC2014 configuration is VT100. The referenced
[RP2040 terminal board](https://rc2014.co.uk/rp2040-vga-terminal/) documents an
80-by-30 display and VT100-style sequences, reinforcing the need to qualify actual
geometry and supported operations. These are integration considerations for the
console workstream; they introduce no storage requirement in this contract.
