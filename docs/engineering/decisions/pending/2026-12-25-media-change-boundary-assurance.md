# Qualify media-change recovery and image boundaries separately from unsupported live replacement

Subject: Family-wide storage
Category: Engineering assurance and filesystem integrity
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 25 December 2026 · Standard 1.4.1, Banked 1.1, matched original DRI CP/M 2.2 · Implementer-selected elaboration of owner-authorized AS-12

## Context

Media replacement and direct-media writers can change allocation or cached data while the operating system retains an earlier view. A successful in-range write on one image does not establish isolation of other images or physical slices. The assurance plan requires explicit mount semantics, reset and restart, rejected-map preservation and cross-target guards.

## Decision

Distinguish supported Banked MOUNT/unmount/remount from exploratory unannounced host-image changes. Compare explicit whole-system reset and selected-drive reset with the same selected drive and after selecting a different drive. Use disposable independently seeded media, exact guest record and ownership checks, full raw comparisons and clean restart. Retain unfavorable results and compare the unchanged DRI CCP/BDOS on the geometry-adapted reference CBIOS. Qualify first/last addressable data and out-of-range backend behavior separately from mount semantics. Do not infer physical slice isolation from separate cpmsim image files. No production recovery policy is selected.

## Alternatives

A successful directory listing alone cannot establish image identity or allocation ownership. Treating unannounced replacement as supported would contradict the recorded media-change constraints; ignoring the observations would conceal the consequence of stale allocation state. Testing only CP/M file operations would not establish private provider boundary behavior. Physical RomWBW slice and FAT-backed mapping require distinct release-identified, device-level evidence.

## Reason

The observed distinction between successful reset and stale cached state makes the applicable interface contract essential. Separate guest-visible integrity, raw ownership, media identity, read-only refusal and physical range evidence. Preserve stock differences rather than categorizing every discrepancy as a BetterCP/M defect.

## Consequences

All supported explicit Banked mount operations, rejection controls, reset recovery cases and tested cpmsim image boundaries meet their respective byte and ownership checks. Unannounced changes are unsafe; the tested stock selected-drive-reset behavior also depends on the selected drive. Report inherited and unsupported behaviors separately. Retain physical adjacent-slice and FAT-backed testing as outstanding, do not certify real hardware or release-wide qualification, and do not authorize remediation or assign a permanent record number.

## Evidence

Checkpoint 12 recovers the prior executed AS-12 workspace and repeats its verifier: 220 media-state, 22 image-boundary, six Banked mount and six private provider boundary groups. Six Banked mount groups preserve existing mappings and media after 54 rejected requests; 12 read-only write refusals preserve bytes; six allowed writes persist with sibling images unchanged. All 22 boundary cases preserve exact expected content and sibling images; 756 observed writes remain within the image. All six provider boundary groups reject invalid requests with no unintended writes. All 22 whole-system reset and 22 alternate-current-drive selected-reset cases succeed; all ten BetterCP/M same-current-drive selected-reset cases succeed. All 44 explicit-reset data-generation cases meet exact expectations. The exploratory and stock-specific unfavorable outcomes are recorded separately in the private evidence archive. The two Banked DRI988 configurations are not admitted; no RomWBW physical-slice test has been established here. Baselines: https://github.com/CPMArchives/BetterCPM/tree/81fcc62d9cb38b133567e9ddc9a74ac65e816b8c and https://github.com/CPMArchives/BetterCPM-Banked/tree/77b757ac574e30402049f25d9dee9be3be002607 . Scope and media reset requirements documented in the Banked engineering guide. No independent assessment of this candidate is claimed.
