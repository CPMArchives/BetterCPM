# Kaypro II/IV common-core engineering acceptance

28 November 2026. **Emulator engineering acceptance**, not release qualification
or physical-hardware acceptance. One implementation produces two disk sets.
The builds capture actual source-file hashes from the implementation working
against base `4cc4f92bab31590195611b6238b5fd25ec07bd02`; their complete checked
contracts and layout/placement records are retained in the candidate manifests.

## Exact reproduction

Use the implementation sources retained with this record and the runtime/ROM
hashes in the provenance. Do not reuse a populated work/output directory.

```sh
python3 -B tools/build_kaypro.py --model II --work build/kaypro-candidate-ii
python3 -B tools/build_kaypro.py --model IV --work build/kaypro-candidate-iv
python3 -B tools/test_kaypro_system.py \
  --image-dir build/kaypro-candidate-ii/profiles/kaypro-ii/kaypro/build/kaypro \
  --output build/kaypro-accepted-ii
python3 -B tools/test_kaypro_system.py \
  --image-dir build/kaypro-candidate-iv/profiles/kaypro-iv/kaypro/build/kaypro \
  --output build/kaypro-accepted-iv
python3 -B tools/test_kaypro_guards.py \
  --image-dir build/kaypro-candidate-ii/profiles/kaypro-ii/kaypro/build/kaypro \
  --output build/kaypro-accepted-ii-guards
python3 -B tools/test_kaypro_guards.py \
  --image-dir build/kaypro-candidate-iv/profiles/kaypro-iv/kaypro/build/kaypro \
  --output build/kaypro-accepted-iv-guards
python3 -B tools/test_kaypro_hardware.py --output build/kaypro-current-hardware
python3 -B tools/test_build_profiles.py
```

## Results

| Check | II SS | IV DS |
| --- | --- | --- |
| Unmodified stock ROM boots the new native image to shared CCP | PASS | PASS |
| DIR and shared STAT MEM | PASS | PASS |
| Unloaded loadable COM capacity: 57,344 bytes | PASS | PASS |
| B: 140-record create/write/close/reopen/read/EOF | PASS | PASS |
| Independent cpmtools extraction matches all 17,920 patterned bytes | PASS | PASS |
| Last logical record write preserves the other three physical-sector quarters | PASS | PASS |
| DMA at 0060H and preservation of default-FCB bytes during writes | PASS | PASS |
| Invalid unit/track/sector refused, read DMA guard unchanged | PASS | PASS |
| Missing B: media returns an error and preserves read DMA guard | PASS | PASS |
| Overwrite disposable TPA, warm boot, retain 56 KiB floor | PASS | PASS |
| ECHO load/list/call/unload and restored TPA | PASS | PASS |
| Warm boot while on B: retains B: | PASS | PASS |
| Reserved surface and every active system file unchanged | PASS | PASS |
| Independent filesystem checks | PASS | PASS |
| Corrupt stage 1, corrupt stage 2, foreign stage-1 binding stop before CCP | PASS | PASS |

The standalone hardware suite additionally reads the final physical sector and
performs full 512-byte writes/readback on both drives and all sides, rejecting
invalid unit/cylinder/sector/side requests. It compares the complete images
against exactly expected mutations and checks original media hashes.

The unchanged shared BDOS and raw CCP binaries are byte-identical between
II and IV. Their hashes are retained in `shared-core.json`. Private checked
carriers have distinct profile identities, as required. Separate capacity
checks enforce the BIOS, disk service, file loader, tables, staging buffer,
resident state and upper boundary. The native read buffer is separate from
the shared checked-carrier workspace.

## Emulator dependency

The supplied JAR's write DRQ signal is not reflected in its status register.
A scoped controller build adds two DRQ-status updates. The supplied source
rebuilds to a WD1793.class byte-identical to the class in the JAR, proving the
baseline. `drq-regression.json` records the original failure and corrected
assertion/consumption result, source hashes, class hashes and runtime version.
The installed JAR and original ROMs/disks are untouched. A fresh private class
folder takes precedence on the test/interactive classpath. No upstream emulator
binary or ROM is included in the repository.

The guest uses ordinary hardware ports, and the Z80 executes all transfers.
The headless harness sends keyboard input and reads screen/memory state; it
cannot inject guest memory or emulate a disk-service call. The passing native
adapter uses bounded polling and never activates the HALT-gated NMI circuit.
It does not patch 0066H. This supersedes the initial HALT/NMI diagnostic's
unbounded-transfer limitation; historical first-stage evidence remains intact.

The generated host disk view is 40 logical cylinder tracks with 10 SS or
20 DS physical-sector slots and 512-byte sectors. The reserved-track count is
5 or 3 respectively. This is a host linear view: the IV still has two physical
sides with IDs 0–9 and 10–19. Earlier synthetic/side-track host descriptions
failed independent extraction and are not the accepted view. Guest data and
the corrected independent extraction agree byte-for-byte.

## Remaining scope

No geometry descriptor/setters, CONFIG, SYSGEN, DUP/SYSBUILD or installer is
shipped in this bring-up collection. Ordinary portable RSXs work; platform
screen-provider modules remain refused pending a qualified native backend.
There is no clock provider. Full control-code/keyboard/utility compatibility,
installation, cross-media interchange and final release disk organization,
startup/sign-on and packaging remain separate work. The emulator override's
upstream/redistribution conditions must be resolved before bundling it.
