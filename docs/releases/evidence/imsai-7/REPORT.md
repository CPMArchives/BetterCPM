# IMSAI-7 release preparation — 29 November 2026

**PASS — additive IMSAI packages prepared locally; not published.** OS version
remains 1.3. Frozen package source is `52a9699e8c7a11e05cd1a9381d424c48e96548d7`.
Later documentation-only commits record these frozen results and do not replace
that source identity. The default maximum loadable COM remains **57,344 bytes
(56 KiB)** and runtime ABI-5 disk formats remain supported.

## Release packages

The `packages` directory contains the System, three Utilities and blank Work
media, persistent launcher, tested native emulator, ROMs, offline simulator
sources, licenses/notices, matching Source ZIP, artifact ledger and checksums.
The Source ZIP includes maintained implementation and prepared native inputs.
No original reference CP/M library disks are redistributed.

- `BetterCPM-1.3-IMSAI-Source.zip` — 10,843,881 bytes; SHA-256 `67b4a3efbcc9220f0d39a69ca2a6094dad25952185d6142b7a7dd539e999ba8d`.
- `BetterCPM-1.3-IMSAI.zip` — 2,204,999 bytes; SHA-256 `f693cb31370d7e1d626173e3bedf06e037ae7f77d586689bb22b3dbc02afd8b7`.
- `IMSAI-RELEASE.json` — 1,195,194 bytes; SHA-256 `aca3da6182be066797dbd97627b76f7e5c474af74e3f6640b892fbd146a6564a`.
- `SHA256SUMS-IMSAI-1.3.txt` — 272 bytes; SHA-256 `72d871c447d546c1184acb8e8fd6723371fc56d970a3ecdd70c7bbe8fa489c69`.

## Platform and compatibility qualification

All **14 platform gates PASS**. The independent automatic rerun passes all 269
required rows. All remaining 161 required cards also PASS: the final combined
count is **430 PASS, 0 FAIL, 0 BLOCKED**. The per-card table and witness hashes
are in `required/required-results.tsv` and `required/result.json`.

Card 0397 compares against the pinned original CP/M reference. There are no
normalized state differences. It intercepts the public page-zero WBOOT jump
and checks drive B/user 7, IOBYTE 95h, page-4 71h, C3 gateway opcodes and 22h
version. This is the exact DRI restart contract requested by the user.
Runtime formats, actual sector IDs/DMA boundaries, native SYSGEN, persisted
CONFIG, reader parity/EOF, console/IOBYTE routing, full-TPA overwrite/recovery
and media integrity retain their individual receipts. All four complete
release volumes also pass independent read-only fsck without byte changes.

The first shared-core fixture failed because it hardcoded development identity
while the release media uses assigned identity. The fixture now uses the tested
media identity. Its corrected comparison passes: BDOS, RCP and file-loader
bodies match at the same addresses; shared CCP sources retain the documented
platform hook conditional. The original failure and corrected receipt remain
under `platform/history`. The accepted 14-gate receipt records this rerun.

The initial qualification media was built at `32ad2fcf`; source freeze at
`52a9699e` adds only two qualification-harness corrections. All four complete
images are identical across those builds, as recorded in
`release-build-comparison.json`. No OS implementation changed in IMSAI-7;
`additive-scope.json` records the sole source-tree change (adapter README),
unchanged version registries and frozen platform-release metadata.

## Package and source checks

Two independent packaging invocations from the same frozen inputs produced
identical media ZIP, Source ZIP, ledger and checksum bytes. This is a packaging
repeatability claim; independent qualification transcripts contain run-specific
bytes and are not claimed to reproduce across fresh test campaigns.

The actual unpacked product passes ZIP/member hashes, real MPU-A ROM boot,
automatic release banner, 57,344-byte capacity, native HELP, clean BYE exit,
all-four-disk persistence, safe utility remount backup and unchanged templates.
Its bundled offline simulator source rebuilds the exact accepted executable.
The Git-free Source ZIP rebuilds **all four complete accepted disk images
byte-for-byte**. A one-byte alteration to the accepted System image is rejected
before any package output directory is created. See `unpacked/result.json`,
`package-reproducibility.json` and `tamper-rejection.json`.

The first launcher smoke timed out because the test waited for process exit
without draining final serial output. Waiting for `System halted` fixes the
harness; the product launcher/OS required no change. Both transcripts remain
in `launcher-smoke`.

## Pins, tools and reproduction

- z80pack: `91fd28eb04e675c2127df88ed3f40675e15282e2`.
- Qualified emulator SHA-256:
  `1274cbcb2fac2332e9eeab7d8bfb3db363f0ef3b1aa71b7a7bc577e9d9a4fd71`.
- Independent suite: `a9a878fcd2e36698c7e856654a85847a004fdd20`.
- Original CP/M reference disk SHA-256:
  `2ffc07a06da68dceceac70a338ae989f8d586742323d1d765ec41d419b98a90a`.
- Recorded z80asm 2.1 binary SHA-256:
  `edc437faf8b685efe0d408aa18830d844eaf9393f6f1f030187ef720f75433fc`.

`REPRODUCE.sh` records the complete build, platform/card qualification, repeat
packaging and unpacked-source rebuild commands with fresh output locations.
The pinned suite, IMSAI-6 baseline accounting and separately acquired original
reference media are independent qualification inputs. The product itself has
no historical reference-disk dependency. Host/compiler/make/cpmtools records,
build logs, manifests, generated binaries and transcripts are retained here.
The recorded native assembler is supplied for exact builds; its exact source
revision is unknown. Compatible pinned upstream source is supplied, with that
limitation explicitly documented. Other hosts need their own runtime validation.

## Documentation and publication boundary

Installation/support/README and the platform roadmap now describe the prepared
IMSAI addition, disk/session behavior and rebuild boundaries. The roadmap also
refreshes Kaypro II/IV, Cromemco and RomWBW from the live 1.3 asset inventory.
Before/after read-only GitHub inventories confirm all **33 existing assets**,
the release metadata and target are unchanged. No upload, tag update, asset
replacement or publication was performed. Physical IMSAI hardware and optional
suite rows remain outside the claims. There are no release-qualification
blockers for the stated pinned emulator target.

## Additional prior-evidence audit

A separate audit of the previous IMSAI-6 archive found 9,056 manifest entries
unchanged and one absent zero-length `required/survey/0570/printer.txt` entry.
Its expected hash is the empty-file SHA-256. No prior archive files were edited
or silently recreated. This historical retention gap is recorded in
`prior-evidence-preservation.json`; fresh IMSAI-7 card 0570 evidence and the
complete rerun provide the release qualification.
