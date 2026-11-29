# IMSAI-9 main integration qualification

**PASS for the merged source** in [PR #704](https://github.com/CPMArchives/BetterCPM/pull/704).
The tested integration source is `c4030f29473bf73194b9a78956e3e346c4240a12`,
combining IMSAI with main `eeac905b9564a1be069dffe783504d40afbb3827`.
PR #704 merged as `f0935dd58efbfa4f617d7837edc7461375abc0d0` while local
qualification was running. Final validation then passed all gates. The merged
tree is byte-for-byte identical to the tested source tree; all compiled inputs
were independently verified against that merge. The documentation/evidence
follow-up changes no compiled inputs.

## Integrated-source checks

- All **14 IMSAI platform gates pass** on a fresh four-volume release build.
- Independent automatic tests pass all 269 required rows; all remaining 161
  cards pass. Total: **430 PASS, 0 FAIL, 0 BLOCKED**.
- Exact DRI physical-error restart has no normalized differences and intercepts
  the public page-zero WBOOT jump. The 56 KiB overwrite/recovery, native reader,
  runtime ABI-5 disk formats, native SYSGEN and saved CONFIG gates pass.
- The default loadable COM remains **57,344 bytes**, with the E106h gateway.
- All 34 profile/packing/component-input/registry host regressions pass.
- Fresh RomWBW, Kaypro II and Kaypro IV builds pass their live common-core
  system tests, including file I/O, 56 KiB overwrite, RSX lifecycle, warm boot
  and independent host readback. These are scoped integration regressions,
  not replacement full release qualifications for those platforms.

[validation.json](validation.json) binds the tested source, image, suite,
emulator and individual gate receipts. The [required-card table](required-results.tsv)
retains all 161 follow-up verdicts; the other 269 are in the automatic gate.
The full build, transcripts, per-card witnesses and logs are retained in the
workspace `docs/engineering/evidence/imsai-9` beside the repository.

## Conflict resolution and preservation

The integration retains all existing main component/distribution registrations
and the RomWBW/Kaypro profiles, flags, display callbacks and checked-loader
paths. Platform tests retain the established memory boundaries for every
supported profile. OS/subsystem/utility version registries and frozen 1.3
release metadata are unchanged.

Automatic merging dropped IMSAI from a newly generalized ANSI branch-compaction
condition. The build rejected the oversized display path before qualification.
Adding IMSAI to that existing condition restores the 1,759-byte complete path
inside the unchanged 1,792-byte budget; it reserves no permanent display RAM.
No allocation limit was relaxed. Initial failed build/import-invocation logs
are retained separately; the final committed build and corrected test invocation
are the accepted runs.

The source merge retains full source ancestry, including published source
freeze `52a9699e8c7a11e05cd1a9381d424c48e96548d7`. The published assets are
still exactly the IMSAI-7 bytes verified at [IMSAI-8 publication](../imsai-8-publication/README.md).
New main builds have their own private build identities after incorporating
other platform sources. They do not replace or repack the public downloads.

## Reproduction

From the tested source, use fresh output directories:

```sh
PYTHONPATH=tools python3 -B -m unittest tools/test_build_profiles.py tools/test_command_packing.py tools/test_component_inputs.py tools/test_component_registry.py
python3 -B tools/build_imsai.py --release --collection --work /fresh/imsai-9-build
python3 -B tools/qualify_imsai_platform.py --build-root /fresh/imsai-9-build/profiles/imsai-fullram/imsai --simulator /qualified/reference-host/imsaisim/imsaisim --suite /pinned/romwbw-compat-suite --output /fresh/imsai-9-platform
python3 -B tools/qualify_imsai_required.py --baseline /retained/imsai-6/compatibility-accounting.json --image-dir /fresh/imsai-9-platform/collection-view --candidate-dir /fresh/imsai-9-build/profiles/imsai-fullram/imsai/build/imsai --simulator /qualified/reference-host/imsaisim/imsaisim --suite /pinned/romwbw-compat-suite --output /fresh/imsai-9-required --phase all
```

Use the same pinned simulator, independent suite and separately acquired
reference disk as recorded by IMSAI-7/8; tools and exact hashes remain in the
validation receipt. Other-platform commands use `build_romwbw.py --release`,
`build_kaypro.py --model II --release`, `build_kaypro.py --model IV --release`,
and each corresponding `test_*_system.py` on disposable outputs. Kaypro uses
the existing isolated VirtualKaypro write-DRQ test-harness correction; no
installed emulator JAR is modified.

No publish, release-edit, asset-delete, tag-write or version-bump action is
part of IMSAI-9. The merged source tree is verified in
[source-merge-verification.json](source-merge-verification.json). After the
documentation-only follow-up, the final main tree, all 37 published assets and
all seven tags are checked against the retained before-task inventory. The
post-merge receipt is retained in the full workspace evidence and linked by
the completing chat; the PRs record their GitHub merge commits.
