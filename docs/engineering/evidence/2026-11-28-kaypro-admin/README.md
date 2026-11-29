# Kaypro II/IV configuration and native installation

28 November 2026. Emulator engineering acceptance; not release qualification
or physical-hardware acceptance. This extends the earlier common-core record.
One implementation retains separate fixed SS and DS disk sets.

## Reproduction

Build both profiles using `tools/build_kaypro.py --model II` and `--model IV`,
with fresh `--work` directories. For each generated image directory run:

```sh
python3 -B tools/test_kaypro_admin.py --image-dir IMAGE --output FRESH-ADMIN
python3 -B tools/test_kaypro_admin_refusals.py --image-dir IMAGE --output FRESH-REFUSALS
python3 -B tools/test_kaypro_system.py --image-dir IMAGE --output FRESH-CORE
python3 -B tools/test_kaypro_guards.py --image-dir IMAGE --output FRESH-GUARDS
python3 -B tools/test_config_validation.py
python3 -B tools/test_build_profiles.py
python3 -B tools/test_kaypro_geometry.py
```

`IMAGE` is `WORK/profiles/kaypro-ii/kaypro/build/kaypro` or the IV equivalent.
The runtime requirements and private DRQ-status correction are documented in
[the adapter](../../../../src/platform/kaypro/README.md). All tests operate on
private media copies through ordinary emulated Z80/controller execution.

## Accepted behavior

The retained per-model results cover two-drive CONFIG discovery, refusal of
geometry changes without writes, saved startup and IOBYTE, shared PDS menus,
unchanged live routes/owners during saves, and cold application of all settings.
The saved MCL choice executes both commands of `HELLO;HELLO`.

Native `SYSGEN B:` preflights the complete checked source surface and manifest,
requires an empty matching formatted target, copies and reopens files, verifies
reserved records, and commits the boot parameter record last. Independent
cpmtools extraction compares every installed file against the candidate hash;
the complete installed 160-record surface matches the configured source.
The installed disk cold boots with inherited startup/PDS/IOBYTE settings.
A populated target and a corrupted source file are refused before target writes.
Separate refusal cases cover a damaged reserved source byte, missing B: media,
and an invalid source target; their media hashes remain unchanged.

The core regression retains 57,344 bytes of unloaded COM capacity and covers
BDOS multi-extent file I/O, independent extraction and filesystem checks,
last-sector read-modify-write, low DMA/default-FCB preservation, invalid and
missing-media requests, TPA overwrite/warm boot, ECHO RSX lifecycle, and B:
retention. Three corrupted-carrier cases stop before CCP entry on each model.
The raw shared BDOS and CCP are identical across II/IV (`shared-core.json`).
All 11 build-profile tests, three configuration-validation tests, and the
independent legacy-binding geometry test pass. The IV binding uses cylinder
tracks and continuous side-one sector IDs; the geometry test decodes its flags
independently and checks every logical record against the native mapping.

## Retained evidence and limits

Each model directory contains the exact candidate/build contract, installer
CRC manifest, runtime provenance, final administration/refusal/core/guard
results and observed screens. Candidate status text describes its state at
build time; the companion result files record subsequent acceptance. Private
identities bind the generated carriers; the manifests retain source hashes.
Historical evidence remains unchanged.

Function 181 supports fixed two-drive ABI 5 queries and identical setters;
geometry changes, unbinding and formatting remain refused. DUP/SYSBUILD,
formatting, cross-format interchange, broader utilities and native screen
providers, final disk-set organization and release packaging remain pending.
No emulator, ROM or original disk is bundled. Emulator redistribution/upstream
conditions remain separate from this engineering milestone.
