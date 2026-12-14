# BIOS correction and storage qualification receipts

Interpretation, commands and limitations:
[qualification report](../../BIOS-Overflow-and-Storage-Qualification.md).
Exact base revision, source hashes and receipt hashes: [manifest.json](manifest.json).

- `shared-storage.json`: 32 assembled shared-BIOS/common-mapper case groups.
- `routing-profiles.json`: 4,096 canonical input-routing cases and size guard.
- `romwbw-*.json`, `imsai-*.json`: fresh native guest/host checks, with image and
  emulator identities. No physical-board qualification is implied.
- `cpmsim-acceptance.json` and `cpmsim-cases.json`: full acceptance function and
  its individual results on the newly built checked cpmsim image. These are
  separate from the failing packaging banner assertion.
- `model4-complete-build.log.json` and `cpmsim-packaging.log.json`: exact failed
  command logs, base64 encoded with a decoded-byte hash. Neither is a pass.
- `model4-disk-config.json`: host launch blocker; no guest result claimed.

The existing direct BIOS/retry/build-guard command outcomes are recorded in the
manifest. Generated binaries, fixture listings, disk copies and dependencies
remain reproducible intermediates rather than release replacements.
