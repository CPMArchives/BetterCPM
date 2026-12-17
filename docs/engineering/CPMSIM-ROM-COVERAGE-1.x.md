# cpmsim protected ROM coverage on 1.x

The [current-only boot option](CPMSIM-ROM-RETURNING-1.x.md#current-only-command-lookup-at-boot)
on the D506h compatibility build reaches **430 of 430** required cases
cumulatively with default persistent-data sizes. With A0 fallback the
default result remains **428 of 430**.

**Audit of `c9431da8` on 14 December 2026.** The integrated execute-in-place
(XIP) tests passed. The audit found that a different HEX file could receive
the same success report. The [identity correction](#identity-correction)
in `05f602a9` closes that gap. [Protected guest storage](#protected-guest-storage)
passed on three development disk sets at `ce7d4719`. [Protected CONFIG and reset](#protected-config-and-reset)
passed on the rebuilt disks at `86100204`. [Protected COM capacity and recovery](#protected-com-capacity-and-recovery)
passed on the same images at `7f22e554`. CP/M 2.2 accounting remains open.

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

## Coverage at the original audit revision

| Area | Evidence at this revision | Limit of the result |
| --- | --- | --- |
| Placement and initialization | [Builder](../../tools/build_z80pack_image.py) runs the inventory, RAM map, template, cold initializer, packing, reference and relocation checks. All 26 cpmsim owners and 16 DPH pointer fields are checked. The template is 2,428 bytes. The ROM has 448 spare bytes. | Disk pointers in the initialized template are checked statically. Compare live pointers after disk changes and recovery. |
| Locked ROM | [Guard probes](../../tools/test_cpmsim_rom_guard.py) reject CPU and DMA writes at E000h, guest unlock and boundary changes. Reset reinstates protection. An unguarded control permits the same CPU write. The integrated boot starts at FE1Eh with DF00h–FFFFh protected. | The standalone probe named `execute-in-place` starts at D600h, below DF00h. The integrated cold entry supplies the protected execution evidence. Probe the first protected byte and the last writable byte separately. |
| Boot, command return and extensions | [Boot test](../../tools/test_z80pack_rom_boot.py) exercises DIR, HELLO, CPX shadowing, reconstruction across WARM, unload and transient fallback on the default profile. ECHO unload restores 53 KiB. TEST returns 5253h via Function 182 before and after WARM on all profiles. The [XIP driver](../../tools/test_z80pack_rom_xip.py) checks 19 overlay artifacts and 863 relocated references. | Successful transactions leave failure rollback, stateful reconstruction and malformed inputs untested here. |
| Stacks and workspace | Loader, system and BDOS retain 42, 12 and 10 bytes respectively in all nine boot runs. The [workspace test](../../tools/test_rom_workspace_lifetimes.py) checks two 512-byte halves, relocation targets and source invariants for three uses including the 943-byte CONFIG overlay. | Stack figures apply to the boot workload. [Help and version queries](Utility%20Version%20Qualification.md) previously left 10 system bytes. The workspace checks do not execute every overlap or I/O failure path. |
| PDS and capacity | [Map checks](../../tools/test_cpmsim_stat_maps.py) verify owner ranges, costs and restoration. The minimum, default and maximum owner configurations report 54,400, 54,272 and 53,376 COM bytes. STAT MEM leaves the A image unchanged. | A reported limit does not prove an exact-size load, entry and return or rejection one record beyond it. The default meets the 53 KiB target. Optional allocations reduce the limit. |
| Disk and CONFIG | Protected runs read directories, transients and modules. The boot test reproduces the 110 CONFIG relocation words and selects startup settings by writing two BCST records **on the host** before boot. | The guest never performs a CONFIG save in this run. The DMA violation test targets memory. Neither verifies a successful guest file write or persistence. |

## Reproduced gap in image identity

At `c9431da8` the driver hashed `rom-boot.bin` against `rom-boot.json`. Both
guest runners loaded `rom-boot.hex`. The report omitted the HEX digest and
simulator identity.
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

## Identity correction

The [boot verifier](../../tools/test_z80pack_rom_boot.py) checks the BIN
hash, DF00h–FFFFh extent and accepted FE1Eh entry, then compares the entire
HEX file against the [builder’s deterministic encoding](../../tools/build_z80pack_rom_boot.py).
This requires the exact build output, including record order, checksums,
line endings and the start record. Both protected guest runners launch
private copies of the verified bytes.

The XIP driver removes the previous combined receipt before validation.
It rechecks the simulator and boot inputs before publishing the new report
by atomic replacement. The report retains `image_sha256` for the BIN and
adds `hex_sha256`, `entry` and `simulator_sha256`. The original audit record
above preserves the pre-fix evidence.

Run the [identity regression](../../tools/test_z80pack_rom_identity.py)
after a successful XIP run using the same image and simulator.

```sh
python3 -B tools/test_z80pack_rom_identity.py --image-dir "$IMAGE" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim"
```

At `05f602a9` all three original disk sets passed again, with 45 protected
maps and 45 RAM comparisons. Removing the three added fields and serializing
with the original formatting reproduced each prior report hash. The HEX and
simulator hashes matched the independent audit. The complete new reports
had these SHA-256 digests.

| Build | Updated XIP report SHA-256 |
| --- | --- |
| CCS 332 KiB, focused | `7934d8720bd165dd800aedef180f4efc5cd2be14453fa8f824f8c1227045f7f5` |
| Dictaphone 692 KiB, focused | `e4ec20d41e6890b68da31efdda9666bcff9d1c469f1e6c199471e10754b0975d` |
| Dictaphone 692 KiB, development | `a82ebd850dd6a36de81fefbe254033ea46cad64fee08a9fa277af4d788e0f104` |

The integrated, standalone boot and standalone STAT drivers each rejected
the corrected-checksum padding change, a changed entry with a valid
checksum, a missing start record and an extra record. Each integrated
failure removed the seeded success report. In a separate disposable 332 KiB
run, replacing the source HEX after the first boot profile let the remaining
guests finish on the original snapshot. Final verification refused to
publish a receipt.

## Protected guest storage

At `ce7d4719` the [XIP driver](../../tools/test_z80pack_rom_xip.py) runs
the [storage test](../../tools/test_z80pack_rom_storage.py) with the same
verified HEX bytes and guarded cpmsim as the boot and STAT checks. All
28 sessions passed on the original audit media. The
[storage record](evidence/2026-12-14-cpmsim-rom/guest-storage.json) retains
the report hashes, input identities, guest results, stack reserves and
changed raw 128-byte record indices. Both 692 KiB runs produced identical
workload results on B. Their A disk hashes are recorded separately.

| Development disk | Physical sector | Sessions | Raw B records overwritten individually |
| --- | ---: | ---: | --- |
| Focused CCS 332 KiB | 256 bytes | 8 | 238, 239 |
| Focused Dictaphone 692 KiB | 512 bytes | 10 | 296, 297, 298, 299 |
| Full Dictaphone 692 KiB | 512 bytes | 10 | 296, 297, 298, 299 |

Each session starts a new emulator, checks the DF00h protection banner
and requires a clean exit. The [guest probe](../../tests/fixtures/conformance/rom-file-io.mac)
runs from C and uses BDOS on B. The host compares the entire B image
with an independent expectation after exit. A, the prepared C and D must
remain byte-identical throughout the campaign.

- **Sequential writes.** The guest creates PROBE.DAT, writes 19 distinct
  records across two allocation blocks, closes it, then reopens it after
  WARM and checks all 2,432 bytes and EOF. The host constructs the expected
  image with cpmtools, preserving the erased allocation tail and GUARD.DAT.
- **Random writes.** Each new boot verifies the previous state before
  Function 34 updates one 128-byte record. After close and WARM the guest
  checks the whole file again. Only the targeted record changes. A final
  cold boot and independent host extraction confirm the saved contents.
- **Refusals.** A random write to a read-only file reports `File R/O`.
  With every allocation block occupied, the first sequential write to an
  existing empty file returns 02h. Both images stay unchanged.
- **Media replacement.** The [media witness](../../tests/fixtures/conformance/media-change-probe.mac)
  uses A:STAT.COM as its directory lookup anchor. While the guest waits
  for input, the host replaces the private B image in place. The guest
  finds the replacement file and observes write protection. An attempted
  create reports `Disk R/O`. A separate run uses Function 37 to reset B,
  then creates and closes CREATED.TXT. Only its empty directory entry
  changes. These comparisons use the replacement as their baseline.

Minimum free stack space was 42 bytes for the loader, 12 for the system
and **8 for BDOS**. The BDOS reserve meets the existing threshold exactly.
In separate negative checks on the 332 KiB fixture, changing a sibling
byte at offset 30,592 or changing A after guest exit caused the host
comparison to fail.

This covers the tested warm-boot persistence path and selected record
preservation and media-change cases under the [storage contract](Storage-Correctness.md).
It leaves other surfaces, physical removal, power loss, write-back caches
and injected controller errors outside the evidence. Future ports must
recheck geometry, media-change policy and stack limits on their own builds.

The integrated driver writes the measurements under `guest_storage` in
`rom/rom-xip-qualification.json`. To rerun just the guest storage cases,
use the same image and qualification simulator with Expect, cpmtools and
the cross assembler at `~/bin/z80asm`.

```sh
python3 -B tools/test_z80pack_rom_storage.py --image-dir "$IMAGE" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim"
```

## Protected CONFIG and reset

The paired development disks contained CONFIG.COM but omitted PDSCONF.OVL.
Selecting F on the original focused 332 KiB disk requested the missing file.
The [builder](../../tools/build_z80pack_image.py) at `257b0bd6` includes the
matching 2,048-byte overlay on both RAM and ROM development disks. The
manifest-driven distribution uses a separate path. Each disk retained its
previous CONFIG.COM records. The ROM BIN and HEX matched the earlier
builds byte for byte.

The [CONFIG test](../../tools/test_z80pack_rom_config.py) at `86100204`
passed all 15 protected sessions. The [run record](evidence/2026-12-14-cpmsim-rom/guest-config.json)
retains image identities, commands, guest messages, changed byte offsets,
exit status and stack margins. The integrated rerun also passed all 28
storage sessions, 45 protected and 45 RAM comparison maps and the boot
identity regressions.

| Development disk | CONFIG sessions | Raw A byte offsets changed by the successful save |
| --- | ---: | --- |
| Focused CCS 332 KiB | 5 | 140–141, 1041–1043 |
| Focused Dictaphone 692 KiB | 5 | 140–141, 273–275 |
| Full Dictaphone 692 KiB | 5 | 140–141, 273–275 |

Each run starts with private copies. The host places a valid two-record
BCST with startup command VER on A. CONFIG F selects 384 HISTORY, 128 MCL
and 512 VAR bytes. The save menu writes the pending cold-boot settings.

- **Write refusal and retry.** With A read-only, CONFIG reported both
  the failed save and the failed restoration. Reopening F showed the old
  saved choices and the new pending choices. The entire disk was unchanged.
  After restoring write permission, a fresh guest saved and verified the
  new choices on that same disk. Only the checksum and the three choices
  changed. The host checked every byte against an independent BCST image.
- **Reset.** Reopening F after success showed the saved choices while the
  active sizes remained 192, 0 and 0. STAT MEM reported 54,272 COM bytes
  before and after WARM. The next cold boot executed VER and activated the
  expanded layout. Its 53,376-byte limit survived WARM.
- **Invalid settings.** Separate cold boots exercised a bad checksum and
  an out-of-range HISTORY choice with a valid checksum. Both suppressed
  VER, reported the fallback, retained defaults across WARM and rejected
  the record in CONFIG F. Neither repaired the disk silently.
- **Live disk tables.** The [Function 181 probe](../../tests/fixtures/conformance/rom-config-dph.mac)
  ran from C after the expanded boot and WARM. It checked ABI 5, compared
  the B binding with the FDF, rejected physical selector 4, detached B
  and restored its full binding. It checked all 16 live DPH pointers at
  each stage. A separate probe expecting the D checksum vector one byte
  too high failed as intended. B, the prepared C and D remained unchanged.

The minimum free stack space was 42 loader, 12 system and 8 BDOS bytes.
BDOS reached the acceptance floor. The protected refusal test blocks
every write. A separate [assembled CONFIG test](../../tools/test_config_startup_save.py)
passed first- and second-write rollback and failed restoration with simulated
I/O. Recovery from a partial write in live cpmsim remains unverified.

The integrated report includes `guest_config`. Rebuild older development
disks before using this driver. Run under an account subject to file write
permissions so that the private read-only copy rejects writes. To rerun
only these sessions with the same prerequisites as the storage test, use

```sh
python3 -B tools/test_z80pack_rom_config.py --image-dir "$IMAGE" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim"
```

## Protected COM capacity and recovery

At `7f22e554` the [capacity test](../../tools/test_z80pack_rom_capacity.py)
passed six boundary sessions and one recovery session on each of the three
development disks built at `257b0bd6`. The [run record](evidence/2026-12-14-cpmsim-rom/guest-capacity.json)
stores the identical guest results once under `shared_cases` and retains
each run's disk and report hashes separately. The integrated XIP driver
requires these checks and records them under `guest_capacity`.

### Measured COM sizes

Each cell gives bytes **accepted / rejected**. Each rejected file has one
additional 128-byte CP/M record. RCP.CPX was present throughout these size
tests. TEST.RSX costs 1,536 bytes in this build.

| HISTORY / MCL / VAR bytes | Without TEST | With TEST |
| --- | ---: | ---: |
| 0 / 0 / 0 | 54,400 / 54,528 | 52,864 / 52,992 |
| 192 / 0 / 0 (default) | 54,272 / 54,400 | 52,736 / 52,864 |
| 384 / 128 / 512 | 53,376 / 53,504 | 51,840 / 51,968 |

The [guest probe](../../tests/fixtures/conformance/rom-com-limit.mac)
executes at 0100h and checks an address-dependent pattern from 0200h through
the final byte. The oversized file has a distinct failure entry. The CCP
reported `FILE WILL NOT FIT` for all 18 oversized loads. Each session
compared the complete STAT MEM map before and after the loads.

The probe checked page zero, the live ceiling, the PDS directory and its
first owner signature where present. It compared the remaining 1 or 65
bytes below the gateway, the three gateway bytes and the next three bytes
at four points. These were before loading, inside the exact-fit program,
after its return and after rejection. These snapshots measure visible state
at those points. They cannot detect an intervening write restored before
the next snapshot. With HISTORY enabled, six Up keys recalled HELLO across
both loads. TEST answered Function 182 and returned `5253h` in each loaded
case.

### Recovery in the largest owner configuration

- WARM preserved a two-command line and its variable expansion. A
  [guest fixture](../../tests/fixtures/conformance/rom-history-reset.mac)
  then inserted a 127-byte record length into a declared two-byte HISTORY
  span. The next warm entry reported `History reset.` The fixture confirmed
  that its new command was the only record. VAR expansion and queued
  dispatch still worked.
- An invalid optional CPX produced `CPX?` and remained listed for removal.
  HELLO.CPX continued to dispatch. In a separate failure a valid CPX
  returned an initialization error. In accordance with
  [Specification 180](180%20CPX%20Initialization%20and%20Rollback.md),
  HELLO then ran the disk transient. Removing BADINIT restored CPX dispatch.
- A malformed RSX was refused. After WARM the CPX and RSX lists, HELLO
  dispatch, saved variable, TEST service and full memory map matched the
  established profile.

All 21 sessions used private media and the DF00h guard. The disk comparison
baseline for sessions loading TEST includes its expected A0 reconstruction
cache. All four images matched their baselines at exit. The minimum stack
reserves were 42 loader, 12 system and 8 BDOS bytes. BDOS reached the
acceptance floor. On disposable 332 KiB copies, changing the last patterned
byte, shortening the oversized file by a record and changing BADINIT to
return success each caused the expected test failure.

The fixed addresses and TEST allocation here belong to the 1.x cpmsim
ROM profile. Recheck them before reusing these fixtures in another layout.
To rerun just these cases, use the same prerequisites as the storage test.

```sh
python3 -B tools/test_z80pack_rom_capacity.py --image-dir "$IMAGE" \
  --simulator "$GUARD/z80pack/cpmsim/cpmsim"
```

## Recommended protected test sequence

**CP/M 2.2 accounting.** The [returning-suite runner](../../tools/run_validation_returning.py)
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

## Returning-suite progress

The [Standard 1.x returning campaign](CPMSIM-ROM-RETURNING-1.x.md) records
273 required passes on each disk set after the cpmsim mapper stack fix.
The [controlled disk table checks](CPMSIM-ROM-RETURNING-1.x.md#controlled-disk-tables)
add seven distinct required cases. [Direct BIOS setup and drive selection](CPMSIM-ROM-RETURNING-1.x.md#direct-bios-setup-and-drive-selection)
add two more on all three sets. The [track and sector translation campaign](CPMSIM-ROM-RETURNING-1.x.md#track-offset-and-sector-translation)
reran these checks on the corrected BDOS and added two cases. The
[DMA and transfer checks](CPMSIM-ROM-RETURNING-1.x.md#dma-transfers-and-write-types)
added three more. The [boot checks](CPMSIM-ROM-RETURNING-1.x.md#boot-wboot-and-gateway-reconstruction)
repeated all preceding cases after the CCP drive handoff fix and added
0464–0466. The [BIOS console checks](CPMSIM-ROM-RETURNING-1.x.md#bios-console-status-input-and-output)
verified 0468–0470 on the same protected images. The
[reader and layering checks](CPMSIM-ROM-RETURNING-1.x.md#reader-and-direct-bios-calls)
replayed the earlier groups after the cpmsim reader parity correction
and added 0471 and 0473. The
[CCP input checks](CPMSIM-ROM-RETURNING-1.x.md#ccp-prompts-and-command-input)
added 0475, 0477 and 0479 on the same images. The
[command recognition checks](CPMSIM-ROM-RETURNING-1.x.md#ccp-command-recognition)
repeated those cases and added 0480–0484. The
[drive and transient checks](CPMSIM-ROM-RETURNING-1.x.md#ccp-drive-selection-and-transient-entry)
added 0485–0489 with the corrected RCP. The
[PATH checks](CPMSIM-ROM-RETURNING-1.x.md#ccp-drive-and-user-lookup-under-two-path-settings)
added 0495 under both settings. The
[load failure and termination checks](CPMSIM-ROM-RETURNING-1.x.md#partial-loads-and-transient-termination)
added six more. The [disk limits and drive resource checks](CPMSIM-ROM-RETURNING-1.x.md#disk-limits-and-drive-resources)
added 0390, 0391, 0405, 0420, 0516 and 0519. The
[controller and operator checks](CPMSIM-ROM-RETURNING-1.x.md#controller-retries-and-bad-sector-recovery)
added nine after the cpmsim retry fix. The
[load rejection and recovery checks](CPMSIM-ROM-RETURNING-1.x.md#load-rejection-and-the-next-command)
added 0540, 0013–0015 and 0020. The
[resident command checks](CPMSIM-ROM-RETURNING-1.x.md#resident-commands-and-dir-visibility)
added 0569, 0570, 0574, 0575 and 0578. The
[ERA, TYPE and recovery checks](CPMSIM-ROM-RETURNING-1.x.md#era-type-and-resident-error-recovery)
added 0572, 0577 and 0579. The
[restart checks](CPMSIM-ROM-RETURNING-1.x.md#ccp-overlay-and-cold-boot)
added 0590 and 0593. The
[device checks](CPMSIM-ROM-RETURNING-1.x.md#raw-disk-and-character-devices)
added 0600, 0606, 0607 and 0612. The
[original DRI utility checks](CPMSIM-ROM-RETURNING-1.x.md#original-dri-submit-and-xsub)
added 0620. Original XSUB rejected the D501h gateway, leaving 0621
open despite the passing native BATCHIO control. The
[console character checks](CPMSIM-ROM-RETURNING-1.x.md#console-character-input-and-output)
added 0052–0062, 0075–0077, 0081–0085 and 0091–0100. The
[buffered console checks](CPMSIM-ROM-RETURNING-1.x.md#buffered-console-input)
added 0106–0109 and 0111–0123. The
[scrolling and printer checks](CPMSIM-ROM-RETURNING-1.x.md#console-scrolling-and-printer-echo)
added 0063–0066, 0078–0079 and 0101–0102. The
[manual directory checks](CPMSIM-ROM-RETURNING-1.x.md#read-only-files-and-ccp-user-selection)
added 0370, 0371 and 0567. The
[character device checks](CPMSIM-ROM-RETURNING-1.x.md#reader-punch-list-and-iobyte)
added 0436, 0438–0440, 0442, 0444, 0445 and 0448. The
[file and disk protection checks](CPMSIM-ROM-RETURNING-1.x.md#file-and-disk-write-protection)
added 0368, 0369 and 0379–0384. The
[logged media replacement checks](CPMSIM-ROM-RETURNING-1.x.md#logged-media-replacement)
added 0143. They also confirmed that the 692 KiB format checks the
first 32 of its 80 directory records. At that point coverage
per disk set was 424 of 430 with the default A0 fallback and
426 of 430 when 0493 and 0494 used current-only `PATH $$`.
The earlier RET path through BIOS WBOOT left 0027, 0503 and
0509 open until Phase 2.
Profile requirements remain open.

The [isolated D506h experiment](CPMSIM-ROM-RETURNING-1.x.md#isolated-dri-xsub-prototype)
passed the original XSUB sequence with the default owners on all three
paired disk sets. The [32-setting matrix](CPMSIM-ROM-RETURNING-1.x.md#xsub-across-all-32-pds-configurations)
on the focused 332 KiB protected disk found four working configurations.
[Warm reconstruction checks](CPMSIM-ROM-RETURNING-1.x.md#xsub-and-warm-reconstruction)
exposed stale-state and mixed RSX reporting failures. A follow-up
[recovery experiment](CPMSIM-ROM-RETURNING-1.x.md#recovering-the-native-gateway)
resolved both in the private export. All 32 installer decisions and
64 COM boundaries stayed the same. A separate
[alignment experiment](CPMSIM-ROM-RETURNING-1.x.md#selective-gateway-alignment)
raised successful XSUB installations from four to 16 of 32 with all
64 COM limits preserved. A [failed first RSX load](CPMSIM-ROM-RETURNING-1.x.md#failed-first-load)
temporarily exposed a higher BDOS address in the 12 moved settings.
The [return-path experiment](CPMSIM-ROM-RETURNING-1.x.md#returning-from-a-failed-first-load)
preserved the operand and jump bytes after missing and rejected
first loads across all 32 settings. The 16 settings that accept DRI
XSUB also preserved the active hook. The
[second-load checks](CPMSIM-ROM-RETURNING-1.x.md#failed-second-rsx-loads)
confirmed that an existing TEST provider remained callable before and
after warm boot in 252 failure cases and 32 additional cases with
XSUB active. Intact HELLO joined TEST in all 42 positive controls.
[Removing TEST first](CPMSIM-ROM-RETURNING-1.x.md#removing-test-before-hello)
preserved HELLO and retired each cache separately in all 288 runs
across the three disk sets. In 288 more runs, the marked B0 HELLO
remained callable after [deletion of its source file](CPMSIM-ROM-RETURNING-1.x.md#removing-the-b0-source-after-loading)
and removal of TEST with the A0 cache intact. With the
[HELLO cache hidden](CPMSIM-ROM-RETURNING-1.x.md#retrying-an-unload-with-a-missing-cache),
all 288 attempts to unload TEST failed safely and succeeded on
retry after restoration. Another 32 focused traced boots verified
both services before warm boot. In all 16 settings that accept
[original DRI XSUB](CPMSIM-ROM-RETURNING-1.x.md#rejected-unload-during-a-dri-xsub-batch),
a rejected unload preserved both services and the pending batch
input. The retry succeeded after XSUB released control and the
cache name was restored. A [readable but damaged HELLO cache](CPMSIM-ROM-RETURNING-1.x.md#retrying-an-unload-with-a-damaged-hello-cache)
also preserved both providers on rejection. All 288 command runs,
32 direct calls and 16 XSUB batches passed, including repair and
retry. A separate [header CRC check](CPMSIM-ROM-RETURNING-1.x.md#distinguishing-header-and-full-cache-crc-failures)
passed on another 288 command runs. In 48 paired comparisons the
manager rejected damaged headers before requesting the payload and
read the payload before rejecting a damaged greeting. With
[premature EOF](CPMSIM-ROM-RETURNING-1.x.md#premature-eof-after-a-valid-hello-header),
all 288 command runs and 48 focused checks preserved both providers
and recovered after repair. The traces distinguished EOF on the
payload read from either CRC failure. A [damaged TEST allocation](CPMSIM-ROM-RETURNING-1.x.md#validating-the-departing-test-allocation)
also stopped removal before the manager copied that size. All 288
command runs and 48 traced checks passed, including the successful
retry after repair.

With [slot 00 occupied by a user file](CPMSIM-ROM-RETURNING-1.x.md#preserving-an-occupied-cache-name),
the manager used slots 01 and 02 and preserved the existing file
through both loads and both removals in all 288 runs. The D501h
totals remain unchanged.

A separate [single-byte payload check](CPMSIM-ROM-RETURNING-1.x.md#one-changed-byte-in-the-hello-cache)
verified refusal, continued service and recovery after restoring
one record. It passed on 32 native settings and 16 XSUB settings
with each of two test helper revisions on the private 332 KiB build.
With [slot 00 occupied during the same failure](CPMSIM-ROM-RETURNING-1.x.md#hello-recovery-with-slot-00-occupied),
TEST used slot 01 and HELLO used slot 02. The unrelated user file
survived rejection, repair and cleanup in all 96 sessions.
The [nonconsecutive slot checks](CPMSIM-ROM-RETURNING-1.x.md#recovery-across-nonconsecutive-cache-slots)
covered all six separated TEST and HELLO pairs and repeated 01/03
with one spare name. All 672 sessions preserved the user files.
The [slot reuse checks](CPMSIM-ROM-RETURNING-1.x.md#reusing-a-retired-test-slot)
covered all ten provider pairs and two layouts with spare names.
In 768 native sessions TEST reclaimed its lower slot twice, and
the surviving service worked after either provider was removed.

The [Phase 1 regression baseline](CPMSIM-ROM-RETURNING-1.x.md#rsx-cache-regression-baseline)
closes the private cache investigation with six repeatable sessions.
All six passed with each helper revision.

[Phase 2](CPMSIM-ROM-RETURNING-1.x.md#direct-ccp-return-without-wboot)
closed 0027, 0503 and 0509 on the maintained paired cpmsim builds.
Ordinary RET reaches the protected CCP continuation without WBOOT,
including from the last byte of a full-size COM. The 11 returning
groups matched their original results on all three disk sets.
Cumulative coverage is **427 of 430** per set by default and
**429 of 430** with current-only `PATH $$` for 0493 and 0494.
Original DRI XSUB (0621) remains open on D501h.

[Phase 3](CPMSIM-ROM-RETURNING-1.x.md#dri-xsub-on-the-paired-compatibility-build)
closed 0621 on the paired D506h compatibility build. Original DRI XSUB
passed with the default settings on all three disk sets and in 16 of the
32 owner configurations on the 332 KiB set. All 64 tested COM boundaries
retained capacity. The default lookup policy leaves 0493 and 0494 open.
The combined ledger uses their repeated `PATH $$` results. Earlier
controlled evidence remains cumulative.

[Phase 4](CPMSIM-ROM-RETURNING-1.x.md#current-only-command-lookup-at-boot)
repeated 0493 and 0494 before the first successful PATH edit on all
three paired sets. The [evidence](evidence/2026-12-17-cpmsim-rom/rom-current-only.json)
also covers eight separate profile cases. The regular Standard
build retains A0 fallback.

The [Standard 1.4 profile comparison](CPMSIM-ROM-RETURNING-1.x.md#standard-14-profile-comparison)
examined the remaining 20 profile cases. Eight matched and twelve
differed, leaving the generic result unchanged. The
[record](evidence/2026-12-17-cpmsim-rom/rom-profiles.json) includes
disk image and transcript hashes for both operator responses.

The [Standard 1.4 follow-up](CPMSIM-ROM-RETURNING-1.x.md#standard-14-xsub-and-console-results)
extended DRI XSUB to all 32 configurations on both paired builds,
preserving every tested COM limit. On the current-only build the
[console comparison](evidence/2026-12-17-cpmsim-rom/rom-profiles-console.json)
now records 14 matches and six differences for those 20 cases.
The cumulative generic count remains 430 of 430 with current-only
lookup and 428 of 430 with A0 fallback at boot.

## Reproduction

Use a clean export of the corresponding image revision for each campaign. Follow the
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
