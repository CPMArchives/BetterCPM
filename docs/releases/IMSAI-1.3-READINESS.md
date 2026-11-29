# IMSAI additive 1.3 platform release

Status: **release packages prepared for review; not published by IMSAI-7**.
OS and package version remain **1.3**. Existing published assets, tag and frozen
identities are unchanged. IMSAI has its own media/source ZIPs, artifact ledger
and checksums. Publication is a separate action.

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
