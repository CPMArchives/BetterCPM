# IMSAI additive 1.3 platform release

Status: **published by IMSAI-8 as additive assets to the existing 1.3 release**.
The [publication record](evidence/imsai-8-publication/README.md) binds the
public downloads to the qualified IMSAI-7 bytes and verifies preservation of
33 existing assets, all seven tags and release metadata.
Completed evidence: [release report](evidence/imsai-7/REPORT.md) and
[machine-readable summary](evidence/imsai-7/SUMMARY.json). Frozen package source
is `52a9699e8c7a11e05cd1a9381d424c48e96548d7`: 14 platform gates and all
430 required cards pass, with no failures or blockers. The unpacked Source ZIP
rebuilds all four release disks byte-for-byte; offline emulator rebuilding,
session persistence and deterministic packaging also pass.

OS and package version remain **1.3**. Existing published assets, tag and frozen
identities are unchanged. IMSAI has its own media/source ZIPs, artifact ledger
and checksums. Publication did not change the release body, target or tags.
Embedded preparation labels retain the historical build-time state; the
publication receipt records the completed upload without changing those bytes.

The target is Z80-only serial z80pack IMSAI, 64 KiB bank-zero RAM, MPU-A ROM,
SIO-2 and four 77×26×128-byte single-density FIF drives. Default maximum COM
capacity is 57,344 bytes. Runtime ABI-5 logical formats are preserved.
See [installation](../platform/IMSAI-INSTALLATION.md) and the
[adapter](../../src/platform/imsai/README.txt).

IMSAI-6 closed all 430 required compatibility cards, including all nine initial
failures and the native READER blocker. Exact DRI physical-error Ctrl-C includes
public WBOOT interception and normalized post-abort state. Reader parity,
full-TPA overwrite/recovery, runtime formats, native installation and saved
settings have explicit receipts. IMSAI-7 reruns qualification on assigned
release-identity media; engineering-image results cannot substitute for it.

The release gate set has 14 platform checks plus the 161 assisted required cards
and the independent 269 automatic required-card rerun. Packaging verifies those
results against the exact System image and simulator hash. Exported matching
source must rebuild every complete volume. Unpacked-package tests cover real
ROM boot, banner/capacity, native tools, utilities, persistence and safe remounts.

The downloadable names are:

- `BetterCPM-1.3-IMSAI.zip` — System, three Utilities, Work template, launcher,
  tested macOS arm64 emulator, ROMs, offline source, notices and evidence.
- `BetterCPM-1.3-IMSAI-Source.zip` — matching maintained implementation,
  original permitted imports, build tools, native prepared inputs and notices.
- `IMSAI-RELEASE.json` and `SHA256SUMS-IMSAI-1.3.txt` — exact artifact identity.

The pinned simulator revision is `91fd28eb04e675c2127df88ed3f40675e15282e2`;
the independent suite is `a9a878fcd2e36698c7e856654a85847a004fdd20`.
Offline simulator sources preserve ROM, memory, SIO and FIF implementations.
No original reference CP/M library disks are redistributed in the product.

Physical hardware and arbitrary foreign resident hooks remain outside the
qualification. Optional/non-required ledger rows are not promoted to passes.
The shared compatibility repairs do not imply a new release of other platforms.
The final IMSAI-7 workspace evidence contains package hashes, source commit,
rebuild comparison, all-card accounting and unpacked-package transcripts.

## Current-main integration

[IMSAI-9 integration qualification](evidence/imsai-9-integration/README.md)
reruns all 14 platform gates and 430 required cards after combining the IMSAI
source with current RomWBW/Kaypro main. The published source freeze and asset
bytes remain unchanged. No OS version bump is implied by merging that source.
