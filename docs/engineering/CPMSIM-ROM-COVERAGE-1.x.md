# cpmsim protected ROM coverage on 1.x

**Audit of `c9431da8` on 14 December 2026.** The integrated execute-in-place
(XIP) tests passed. The driver can accept a different HEX file from the
binary it identifies. Fix that evidence gap first. Live disk writes, CONFIG
saves and CP/M 2.2 conformance under protection still need separate evidence.

[Architecture 27 §§7–10](../architecture/27%20ROM%20and%20RAM%20Ownership.txt)
defines the ownership, reset, immutability and capacity requirements.
The [implementation contracts](../releases/1.0-IMPLEMENTATION-CONTRACTS.md)
distinguish focused XIP checks from release evidence. The [original assessment](CPMSIM-ROM-QUALIFICATION-ASSESSMENT.md#remaining-integration-and-acceptance-work)
supplies the broader checklist. Its E300h estimate preceded the measured
DF00h layout. [Specification 168](168%20z80pack%20Protected%20XIP%20Qualification.md)
records the earlier implementation closure.

This audit covers paired development media. The [released 1.3 cpmsim
configuration](../platform/SUPPORT-1.3.md) uses flat RAM. Its 57,344-byte
default COM limit and its release evidence remain unchanged. The
[roadmap](../releases/1.0-ROADMAP.md) assigns no new release scope here.

## Results on clean builds

A newly reconstructed qualification simulator ran the integrated driver on
three disk sets. Each uses private copies. The [audit record](evidence/2026-12-14-cpmsim-rom/coverage.json)
identifies the simulator, inputs, measurements and negative control. All
four runs printed the same [driver output](evidence/2026-12-14-cpmsim-rom/driver-output.txt).

| Build | Protected boot profiles | Protected STAT maps | RAM comparison maps | Independent HEX check |
| --- | ---: | ---: | ---: | --- |
| CCS 332 KiB, focused | 3 | 15 | 15 | Match |
| Dictaphone 692 KiB, focused | 3 | 15 | 15 | Match |
| Dictaphone 692 KiB, development | 3 | 15 | 15 | Match |

The two Dictaphone builds use the same ROM with different disk contents.
The counts represent executions across three builds and two geometries.
Each profile checks five maps, including TEST loaded across WARM, TEST
removed and RCP removed. The RAM comparisons boot the paired development
disks. They do not exercise the published flat-RAM distribution.

## What the integrated run establishes

| Area | Evidence at this revision | Limit of the result |
| --- | --- | --- |
| Placement and initialization | [Builder](../../tools/build_z80pack_image.py) runs the inventory, RAM map, template, cold initializer, packing, reference and relocation checks. All 26 cpmsim owners and 16 DPH pointer fields are checked. The template is 2,428 bytes. The ROM has 448 spare bytes. | Disk pointers in the initialized template are checked statically. Compare live pointers after disk changes and recovery. |
| Locked ROM | [Guard probes](../../tools/test_cpmsim_rom_guard.py) reject CPU and DMA writes at E000h, guest unlock and boundary changes. Reset reinstates protection. An unguarded control permits the same CPU write. The integrated boot starts at FE1Eh with DF00h–FFFFh protected. | The standalone probe named `execute-in-place` starts at D600h, below DF00h. The integrated cold entry supplies the protected execution evidence. Probe the first protected byte and the last writable byte separately. |
| Boot, command return and extensions | [Boot test](../../tools/test_z80pack_rom_boot.py) exercises DIR, HELLO, CPX shadowing, reconstruction across WARM, unload and transient fallback on the default profile. ECHO unload restores 53 KiB. TEST returns 5253h via Function 182 before and after WARM on all profiles. The [XIP driver](../../tools/test_z80pack_rom_xip.py) checks 19 overlay artifacts and 863 relocated references. | Successful transactions leave failure rollback, stateful reconstruction and malformed inputs untested here. |
| Stacks and workspace | Loader, system and BDOS retain 42, 12 and 10 bytes respectively in all nine boot runs. The [workspace test](../../tools/test_rom_workspace_lifetimes.py) checks two 512-byte halves, relocation targets and source invariants for three uses including the 943-byte CONFIG overlay. | Stack figures apply to the boot workload. [Help and version queries](Utility%20Version%20Qualification.md) previously left 10 system bytes. The workspace checks do not execute every overlap or I/O failure path. |
| PDS and capacity | [Map checks](../../tools/test_cpmsim_stat_maps.py) verify owner ranges, costs and restoration. The minimum, default and maximum owner configurations report 54,400, 54,272 and 53,376 COM bytes. STAT MEM leaves the A image unchanged. | A reported limit does not prove an exact-size load, entry and return or rejection one record beyond it. The default meets the 53 KiB target. Optional allocations reduce the limit. |
| Disk and CONFIG | Protected runs read directories, transients and modules. The boot test reproduces the 110 CONFIG relocation words and selects startup settings by writing two BCST records **on the host** before boot. | The guest never performs a CONFIG save in this run. The DMA violation test targets memory. Neither verifies a successful guest file write or persistence. |

## Reproduced gap in image identity

The driver hashes `rom-boot.bin` against `rom-boot.json`. Both guest runners
load `rom-boot.hex`. The report omits the HEX digest and simulator identity.
The audit independently checked record lengths and checksums, contiguous
coverage of DF00h–FFFFh, equality of all 8,448 bytes with the BIN and the
FE1Eh start address in the final record. All original files matched.

On a private copy of the focused 332 KiB build, keep the BIN, manifest and
disks intact. In the HEX data record at FFF0h change the last padding byte
at FFFFh from FFh to FEh and correct the checksum from 11h to 12h. Leave
the start record unchanged. Remove the copy's old qualification report and
rerun the driver. It returned success and wrote a **byte-identical report**.
The unchanged behavior is expected for unused padding. The unchanged
identity is the defect.

The first follow-up should verify the exact HEX and entry before launch
and record the executed file and simulator hashes in the result. The
[builder](../../tools/build_z80pack_rom_boot.py) emits deterministic HEX.
A regression should reject the corrected-checksum substitution and a
changed start record before boot. A failed rerun must leave no current
success receipt for the altered inputs.

## Recommended protected test sequence

1. **Guest file round trip.** Adapt the [disk boot test](../../tools/test_z80pack_boot.py)
   to the guarded session. Use a disposable data disk. Create and close a
   file spanning a physical sector, reopen and compare it after WARM, then
   verify its contents and adjacent records from the host. Exercise random
   overwrite, read-only refusal, full media and media reset with separate
   fixtures. Check that A stays unchanged.
2. **CONFIG and reset.** Change owner settings through CONFIG F on a private
   A disk. Check that WARM retains the active layout and that the next
   protected cold boot adopts the saved layout. Inspect the saved records,
   unrelated disk bytes, invalid settings, write refusal and recovery.
   Exercise Function 181 on a non-boot drive and verify the live DPHs.
3. **Capacity and recovery.** Run exact-fit and one-record-oversize COM
   fixtures with intact boundary markers, with and without TEST. Exercise
   HISTORY preservation and malformed-state recovery, failed CPX and RSX
   changes, then verify the previous profile and service results.
4. **CP/M 2.2 accounting.** The [returning-suite runner](../../tools/run_validation_returning.py)
   invokes the ordinary disk session. The [historical ledger](../releases/SYSTEM-VALIDATION-FINAL-V052-CARDS.tsv)
   has 627 cards including 430 required and 28 profile-required. Reconcile
   applicability for the ROM profile before assigning results. Begin with
   ENTRYTST, BDOSTEST and BIOSTEST, then DIRTEST, FILETEST, RANDTEST and
   DISKTEST with their prepared media. Account separately for command,
   CPU, console, error and environment cases and external witnesses.
   Carry forward no pass solely from a RAM run.

For each campaign retain the exact loaded artifacts, disk identities before
and after each run, activation banner, commands, guest results, exit status
and stack observations. The current driver uses temporary transcripts.
Separate monitor qualification scripts support ROM runs but were outside
this rerun. Model 4 runtime verification remains independent. Future 2.0
integration must reassess private addresses, caller stacks and test fixtures.

## Reproduction

Use a clean export of the audited commit for the guest build. Follow the
[protected execution procedure](159%20ROM-RAM%20Ownership%20Inventory.md#protected-execution).
For the development inventory in this audit, after the complete system build
also run `tools/build_search.py` and `tools/build_ted.py` with Python 3 and
copy TED.COM from `build/ted-development`, HELP.COM from `build/help` and
FDB.COM from `build/fdb` into `build/utilities`. Build the 692 KiB format
again in a separate directory with `--rom-qualification` for the focused
variant. Use the same qualification simulator for all runs. From the Git
checkout, with the pinned z80pack source available, build it once and run
the driver for each fresh image directory.

```sh
python3 -B tools/build_qualified_cpmsim.py --profile qualification \
  --source "$HOME/projects/git/z80pack" --output "$GUARD"
python3 -B tools/test_z80pack_rom_xip.py --image-dir "$IMAGE" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim"
```
