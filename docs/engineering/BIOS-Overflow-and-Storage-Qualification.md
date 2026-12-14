# BIOS overflow correction and storage qualification

Date: 5 December 2026. Follow-up to the
[cross-platform source audit](Storage-Correctness-Audit-2026-12-05.md).
Scope: fix the canonical standalone Model 4 BIOS overflow; execute applicable
existing and new storage checks on freshly assembled code. No release assets or
memory-layout constants are changed. Exact hashes and receipts are in the
[evidence directory](evidence/2026-12-05-bios-storage-qualification/README.md).

## Cause and correction

The IMSAI compatibility work added BAT-input dispatch to the shared `BIOCONIN`.
That dispatch consumes six more bytes than the old non-CRT-to-EOF branch.
The Model 4 BIOS previously had only one spare byte, so the resulting 762-byte
image exceeded its unchanged 757-byte allocation by five bytes. This was a real
assembled-size failure, not an assembler error or evidence of dirty disk caching.

Keep the BAT/reader dispatch under `IF PL_IMSAI EQ 1`. Other users of the shared
router have no separate reader provider and retain `JR NZ,BIOREADR`, which has
the same observable EOF behavior for all their non-CRT selections. The separate
cpmsim character adapter replaces this router during its production build and
continues to supply its own logical-device behavior.

The canonical Model 4 BIOS now occupies **756/757 bytes**. `MP_MON` remains at
`EC83h`–`EC84h`. The BIOS base, next component, all layout constants and TPA are
unchanged. No size guard was relaxed. Checked platform builds still derive their
internal BIOS addresses from their own assembled listings.

## Checks executed

| Check | Result and precise scope |
| --- | --- |
| `build_bios.py`, `build_bdos.py`, `build_fileloader.py`, `build_system.py` | PASS: canonical resident components assemble within their reservations. BIOS has one spare byte. |
| `test_bios.py` | PASS: actual 17-entry BIOS, HOME/SETTRK, console, 80 logical reads/writes, sibling preservation and error propagation with controlled physical endpoints. |
| `test_bios_retry.py` | PASS: 112 assembled retry cases, sizes 128–1024, inversion, write protection, recoverable/persistent errors and stack preservation. Controller attempt outcomes are injected. |
| New `test_bios_routing_profiles.py` | PASS: 4,096 input cases across eight canonical port-flag selections and all 256 IOBYTE values. Verifies IMSAI reader dispatch, EOF for unavailable routes, zero-parity input and no unintended input consumption. Physical console endpoints are controlled stubs, not complete platform builds. Also verifies the real production size guard rejects an overlapping image. |
| New `test_storage_correctness.py` | PASS: 32 case groups executing the real shared BIOS and production common mapper. Covers four sector sizes, A–D, first/last tracks, both sides, alternate sector IDs, all subrecords and write types. Physical READ/WRITE vectors are controlled devices. |
| `test_bios_build.py` | PASS: oversized BIOS rejected by BIOS/system/disk builders, stale resident BIOS and disk modules rejected, rebuild reproduces the current boot disk. Uses disposable copies of the assembled tree. |
| Rebuilt RomWBW + `test_romwbw_system.py` | PASS: guest file I/O, I/O bounds/DMA probe, 56 KiB overwrite, RSX lifecycle, warm boot, host extraction, cold persistence and wrong-capacity rejection. Pinned emulator/HBIOS configuration only. |
| Rebuilt RomWBW + `test_romwbw_four_drives.py` | PASS: persistent B/C/D mappings, alias refusal, alternating writes through two unclosed FCBs, allocation isolation and independent host readback. |
| Rebuilt IMSAI + `test_imsai_system.py` | PASS: cold/warm boot, 56 KiB, multi-extent B–D files, RSX lifecycle and host extraction. |
| Rebuilt IMSAI + `test_imsai_adapter.py` | PASS: actual resident adapter, A–D, missing/wrong-size/read-only media, address/DMA bounds and whole-image comparisons. |
| Rebuilt IMSAI + `test_imsai_format.py` | PASS: stream admission, aliases, protected targets and exact formatted payload ranges through ABI 5. |
| Rebuilt checked cpmsim + `qualify_checked_distribution.qualify` | PASS: existing full acceptance function, including maximum COM boundary, warm-entry paths, stateful extensions, configuration/boot policy, installation and package failure/refusal cases. Run separately from the packaging banner gate described below; this is not full distribution publication sign-off. |

The new common-storage fixture does not model controller timing or HBIOS bank
switches. Native RomWBW's existing I/O probe separately exercises its DMA crossing
`8000h`. Device faults in the common fixture occur before the simulated sector is
modified; an unchanged medium in that fixture is not a claim of atomic failed
physical writes. Its alias and external-change checks use direct BIOS calls and
do not establish a complete BDOS media-replacement procedure.

## Coverage against the shared SQ cases

| Cases | Evidence now available | Remaining boundary |
| --- | --- | --- |
| SQ-01 | Assembled shared HOME followed by READ on A–D, without intervening SETTRK; sector and DMA preserved. | Full native per-port HOME campaign remains separate; all current adapters retain this shared HOME body. |
| SQ-04/05/06/16 | Common mapper and record code exercise every subrecord in 128/256/512/1024-byte sectors; failed pre-read suppresses WRITE, statuses propagate, explicit retry succeeds. Existing 112-case retry fixture tests inversion and bounded retries. | Full combination of every catalogue format and real controller failure is not claimed. |
| SQ-08 | Common fixture reads sequential aliases coherently. Native RomWBW rejects aliases; IMSAI checks drive isolation and protected aliases. | New slices and concurrent alias users remain future acceptance. |
| SQ-09 | Native cpmsim/IMSAI/RomWBW warm-entry, file persistence and independent readback checks. | Deferred-write ordering does not exist in these adapters and is not qualified. |
| SQ-10/11 | Common direct-BIOS rereads observe replaced/out-of-band data; native formatting and context/binding checks provide narrower evidence. | Full TRS-80 media-removal and filesystem-level raw-access campaign remains blocked/not run; no automatic hot-swap guarantee. |
| SQ-14 | Common flat-RAM DMA crossing with canaries; native RomWBW existing I/O/banked-staging probe. | Banked OS reconstruction and concurrent task ownership are not implemented or qualified. |
| SQ-15 | Common mapping bounds; native IMSAI address/DMA/media faults and RomWBW capacity/binding guards. | No admission of presently unsupported slices or media layouts. |
| SQ-02/03/07/12/13 | N/A to the current port promises: no persistent dirty-sector cache, integrated FAT provider or unallocated-run optimization in the inspected record adapters. | Reopen on implementation; do not treat N/A as a pass for future facilities. |

## Separate blockers observed

1. `build_complete_system.py` assembles the resident components and creates the
   Model 4 image, then its legacy ROM/RAM inventory gate fails: `bdos-live-state`
   records `E3C6h..E408h`, while the unchanged BDOS build emits `E3BFh..E401h`.
   This metadata drift is separate from the corrected BIOS allocation. The full
   command is **not PASS** and ROM-profile qualification is not claimed.
2. `test_disk_config.py` cannot execute trs80gp in this host context: the emulator
   aborts at application startup and a read-only LaunchServices lookup returns
   `1100` (`BOOTSTRAP_NOT_PRIVILEGED`). No Model 4 emulator test result is inferred.
   Model II native execution is subject to the same host restriction.
3. The checked cpmsim distribution build reaches its actual guest prompt and
   reports 57,344-byte COM capacity, but its packaging `boot()` assertion counts
   `BetterCP/M 1.3` both in the platform banner and in explicit VER output, while
   expecting one substring occurrence. The unique cold operator hint occurs once.
   Keep that gate failure visible. The separate full acceptance function passes
   on that freshly built image; the packaging assertion has not been changed.

The local cpmsim lacked MOUNT.COM, so the pinned qualification emulator and guest
tools were rebuilt. Its upstream makefiles could not link under a path with
spaces; rebuilding in `/tmp/bettercpm-storage-host-20261205` succeeded. The full
acceptance function also needed `pyte`; it was installed into a disposable test
dependency directory, then the suite was rerun from the beginning successfully.
These resolved setup attempts are not passing suite receipts.

## Reproduce the focused checks

From an unprofiled checkout, with the existing project assembler available:

```sh
python3 tools/build_bdos.py
python3 tools/build_fileloader.py
python3 tools/build_system.py
python3 tools/test_bios.py
python3 tools/test_bios_retry.py
python3 tools/test_bios_routing_profiles.py
python3 tools/test_storage_correctness.py
```

The native results require the separately rebuilt platform images and pinned
emulators named in their receipts. `test_bios_build.py` additionally requires the
complete boot-image inputs. This change does not publish replacement releases
or claim that the entire cross-platform SQ matrix has passed on physical hardware.
