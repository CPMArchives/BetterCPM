# Kaypro II/IV native disk utility engineering acceptance

29 November 2026. Emulator engineering evidence, not a release or physical
hardware qualification. This extends the earlier ANSI image cohort; historical
evidence remains unchanged.

## Implementation

The System Disk now includes native `DUP.COM`, built from the common disk
walker with a fixed-profile Kaypro adapter. The adapter retains the exact
private resident identity check before accessing private BIOS context fields.
Each complete record operation preserves the caller's selected BIOS drive,
DMA, track and sector. The BIOS descriptor now exposes the existing 512-byte
staging buffer for the walker's read cache; resident allocation is unchanged.
Both DUP images are 10,098 bytes and remain below the private-stack boundary.

`DUP /INIT B:` is logical initialization of matching preformatted media.
It requires current A0:, reads the final logical record and all directory
records before confirmation, invalidates/verifies the boot record first,
then empties/read-verifies the sixteen directory records. It retains old file
data. It is not a physical format or secure erase.

`DUP /COPY A: B:` uses the shared surface walker and verifies each copied
surface. The destination boot record is zeroed and verified before copying,
deferred during the ordinary passes, then committed and independently read
back only after every surface is verified. Cache invalidation forces fresh
reads for boot/directory write verification. `DUP /CHECK A:` and `/CHECK B:`
remain read-only. The interactive menu and quick reference describe the
Kaypro operations; physical `/FORMAT` is refused.

## Acceptance

Each model passes seventeen DUP cases on disposable media:

- Exact initialization mutations: only boot record zeroing and directory
  clearing; original file data, remaining sectors, footer and source unchanged.
- Whole-disk A:-to-B: clone, byte-identical including all free sectors and
  emulator footer, independent filesystem checks, and cold boot from the clone.
- Interrupted copy leaves the destination boot record zero and source intact.
- Read-only full-disk checking with ANSI loaded, zero unreadable sectors,
  byte-identical target and unloaded 57,344-byte COM capacity restored.
- The same full-disk check on media mounted physically write-protected.
- Physical-format, invalid-unit, destructive-source and missing-media refusals.
- Declined initialization/copy confirmations leave both disks unchanged.
- Correct quick reference, mismatched private identity, nonzero current user,
  current drive B:, and write-protected destination checks. Both media remain
  unchanged in every refusal case.

Read and write completion now use their command-specific status masks. The
read mask retains not-ready, record-not-found, CRC and lost-data errors while
ignoring the record-type indicator and unused write-protection bit. The
installed controller reports protection during reads; it no longer turns a
successful protected-media read into a BIOS failure. Writes retain their
write-fault/protection checks. The protected INIT case reaches confirmation,
then refuses its write without modifying either disk.

The common-core suite passes again on both current images: file I/O,
cross-drive BIOS reads/writes, 56 KiB TPA overwrite/warm boot, ECHO RSX
load/call/unload, reconstruction and missing-media recovery. CONFIG/SYSGEN
also passes again with all 28 system files, settings inheritance, independent
installed-file extraction/filesystem verification, installed cold boot and
nonempty/corrupt-source refusal checks.

The utility data disks remain three SS or two DS disks. Identification is
reused only for the 29 same-model COMs with byte-identical padded file hashes;
STAT is queried freshly because its private binding changed. DUP identification
is exercised from each newly cloned System Disk. This does not extend option
qualification of unrelated utilities.

The raw BDOS/CCP remain identical between models and to the preceding ANSI
cohort (`shared-core.json`). Eleven build-profile, three configuration-validation
and one geometry tests pass. The retained component input records match current
source, including the new DUP builder/adapter. `host-checks.json` records the
qualifier hashes and checked input counts.

## Physical-format limitation

The installed sector-image backend passively ignores WRITE TRACK data.
`test_kaypro_format_capability.py` recompiles the pinned, unmodified archived
`SectorFloppyImage.java` and requires byte-for-byte equality with the installed
JAR class. `format-capability.json` retains source/JAR/class hashes and the
resulting limitation. No emulator backend is altered to manufacture a format
pass, and no vendor source, ROM or binary is committed.

The common checked `SYSBUILD` refuses native packaging before its component
walk and is not shipped here. Checked host builds create initial systems;
native SYSGEN creates installed systems on empty matching media.

## Reproduce

Build fresh profiles using `tools/build_kaypro.py --model II --work WORK`
and a separate IV work directory. IMAGE is the resulting
`WORK/profiles/kaypro-ii/kaypro/build/kaypro`, or the IV counterpart.

```sh
python3 -B tools/test_kaypro_disks.py --image-dir IMAGE --output FRESH-DISKS
python3 -B tools/test_kaypro_system.py --image-dir IMAGE --output FRESH-CORE
python3 -B tools/test_kaypro_admin.py --image-dir IMAGE --output FRESH-ADMIN
python3 -B tools/test_kaypro_format_capability.py --output FRESH-FORMAT-CAPABILITY
python3 -B tools/test_kaypro_version_reuse.py --image-dir IMAGE --output FRESH-VERSIONS --baseline docs/engineering/evidence/2026-11-28-kaypro-display/ii
```

Use the IV baseline for IV. The retained disk phases were run in separate
fresh directories with repeated `--phase` selection; `guards` includes all
five additional help/binding/location/protection cases. Reproduction retains
the existing JDK, assembler, cpmtools and installed VirtualKaypro requirements
and scoped write-DRQ correction. All guest transfers use the real emulated
CPU/controller; the harness has no memory-write or disk-service shortcut.

Physical formatting, cross-format interchange, broader utility/terminal
campaigns, final startup defaults, corresponding-source/license companions
and release packaging remain outside this milestone.
