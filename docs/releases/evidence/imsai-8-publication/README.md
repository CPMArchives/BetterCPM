# IMSAI-8 publication — 29 November 2026

**Published and verified** on the existing [BetterCP/M 1.3 release](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.3).
No OS version bump, release replacement or tag change occurred.

## Downloads

- [IMSAI media, utilities and launcher](https://github.com/CPMArchives/BetterCPM/releases/download/v1.3/BetterCPM-1.3-IMSAI.zip)
- [Matching IMSAI source](https://github.com/CPMArchives/BetterCPM/releases/download/v1.3/BetterCPM-1.3-IMSAI-Source.zip)
- [Qualified artifact ledger](https://github.com/CPMArchives/BetterCPM/releases/download/v1.3/IMSAI-RELEASE.json)
- [Checksums](https://github.com/CPMArchives/BetterCPM/releases/download/v1.3/SHA256SUMS-IMSAI-1.3.txt)

The exact IMSAI-7 assets were uploaded without repacking or replacing files.
Frozen source is `52a9699e8c7a11e05cd1a9381d424c48e96548d7`.
All four anonymous public downloads match their qualified byte counts and
SHA-256 hashes. Both ZIPs pass CRC and all **3,735 member hashes** match the
ledger; the downloaded checksum file validates both ZIPs and the ledger.
See [publication.json](publication.json) and
[download-verification.json](download-verification.json).

The media and source retain their build-time preparation labels. The frozen
ledger's prepared/not-published status records IMSAI-7; this separate
publication receipt records IMSAI-8 without modifying qualified bytes.

## Preservation checks

There are now **37 release assets**: the previous 33 plus four IMSAI assets.
All 33 original asset objects were identical at the immediate after-upload
check; stable identifiers, hashes, sizes, URLs and metadata are recorded in
[asset-preservation.json](asset-preservation.json). No existing assets were
replaced, removed or renamed. All seven tag references are identical in
[tags-before.json](tags-before.json) and [tags-after.json](tags-after.json).
The release ID, name, body, target, draft/prerelease state, original publication
time and creation time are unchanged. The existing `v1.3` target remains
`51e1092d01b2a23e6244faaa877a8c5c8d6eb388`.

## Qualification boundary

The downloaded bytes are the packages qualified by [IMSAI-7](../imsai-7/REPORT.md):
14 platform gates and all 430 required cards pass, including exact DRI restart
state and public WBOOT interception. The Source ZIP rebuilds all four disks
byte-for-byte and its offline source rebuilds the accepted native emulator.
The default COM capacity remains **57,344 bytes (56 KiB)** and runtime ABI-5
disk formats remain supported. No OS code or version registry changed during
publication. No additional hardware or host qualification is claimed.

## Reproducible evidence

The complete local evidence is retained under
`docs/engineering/evidence/imsai-8` in the workspace beside the repository.
It contains raw before/after release inventories, tag inventories, upload log,
four anonymous public downloads, preflight hashes, validation receipts and a
SHA-256 evidence manifest. Compact receipts are committed here.

The executed upload used `gh release upload v1.3` with the four qualified
IMSAI-7 package paths and `--repo CPMArchives/BetterCPM`. It omitted
`--clobber`; no release-edit, release-create, tag-write or delete operation was
used. Read-only inventory requests were:

```sh
gh api repos/CPMArchives/BetterCPM/releases/tags/v1.3
gh api repos/CPMArchives/BetterCPM/git/matching-refs/tags/
```

To repeat download verification in a fresh directory, retrieve the four URLs
above with `curl --fail --location --output NAME URL`, run
`shasum -a 256 -c SHA256SUMS-IMSAI-1.3.txt`, and compare all four file hashes
with [preflight.json](preflight.json). ZIP member hashes are recorded in the
downloaded `IMSAI-RELEASE.json`. The upload is already complete and should not
be repeated or replaced when reproducing verification.

Documentation and roadmap updates in the local checkout describe this
publication. This step did not push or merge source changes into the GitHub
repository, edit its release description, or move its existing tag.
