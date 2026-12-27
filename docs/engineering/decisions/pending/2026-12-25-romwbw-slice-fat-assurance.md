# Require adjacent-slice and FAT-host evidence for RomWBW media qualification

Subject: Banked 1.1 RomWBW storage
Category: Engineering assurance and filesystem integrity
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 25 December 2026 · Banked 1.1 · Owner-authorized AS-12 continuation with both TPA profiles; implementer-selected host and fixture matrix

## Context

The preceding AS-12 checkpoint qualified separate cpmsim image files but could not establish adjacent physical slice isolation or FAT-backed mapping. The release includes native HD1K and HD512 slices (installed on RomWBW Combo media) and a standalone image. FAT-backed images may be fragmented and may end partway through a host sector. A successful guest directory listing neither proves file identity nor excludes writes outside the selected slice or image.

## Decision

Use the unchanged released Banked 1.1 boot payloads, official RomWBW 3.6.0 RCZ80_std firmware, pinned EmulatorKit host adapter, and disposable whole-device media. Exercise native HD1K and HD512 Combo and standalone on both 62K and 63K profiles; separately qualify FAT12/16/32 images on SD0, FAT16 on USB0, and FAT16 partitions on both native Combo layouts. Verify profile-specific maximum TPA programs, actual neighbor identities, rejected duplicate/out-of-range assignments, mount identity/rejection/remount, first and last allocated data, exact expected bytes, sector trace confinement, and cold restart. Preserve the distinction between rejecting a read-only FAT file and supporting a readable read-only mount. No production behavior or remediation selected.

## Alternatives

Separate backing CP/M files cannot detect slice addressing errors on one device. Testing guest directory listings alone cannot distinguish stale mapping or unintended sibling writes. Treating cpmsim's /RO syntax or mount policy as portable to RomWBW would assume unsupported equivalence. Emulator qualification is not real controller, timing, removable-media, or hardware qualification.

## Reason

These fixtures isolate address translation independently of guest implementation, retain complete volume comparisons, and place data at the true slice boundary and at a partially occupied FAT host sector. Cross-profile tests establish parity for the actual configurations; separate image-host tests distinguish controller and partition paths. Initial harness timing and mapping assumptions and unsupported /RO expectations were corrected transparently, not counted as passed runs.

## Consequences

18 final groups passed: six native and twelve FAT-backed. The six native workloads made 396 traced successful sector writes, contained in slice 9, reaching its final physical byte and preserving neighbors 8 and 10. The twelve FAT workloads made 216 traced successful sector writes, confined to WORK.DSK's allocated host sectors. All 576 changed records match the independent expected data; FAT allocation tables, directory records, siblings and 256-byte final-sector slack are unchanged. All 36 clean session shutdowns and cold readbacks passed; raw immutable-region digests rechecked against reconstructed release fixtures. RomWBW /RO syntax was rejected, and all six SD0 groups and four IDE0 groups in exploratory trials refused FAT read-only attributes rather than providing a readable read-only mount. Final runs verified rejection and preservation of prior mapping. Recommend documenting this platform distinction; no writable-mount integrity defect established. Do not interpret refusal as evidence for a supported read-only mounted-write path; no hardware, all possible layouts, or all USB FAT widths qualified.

## Evidence

Frozen baseline https://github.com/CPMArchives/BetterCPM-Banked/tree/77b757ac574e30402049f25d9dee9be3be002607 ; RomWBW v3.6.0 release ROM and Combo images; EmulatorKit b145b9003d94af73f92cca7f73c0ab1c6be6951d with the release adapter source blob IDs e2492b5defe97587a6ae849cac4d32b938a194a1 and b5f30063eeb7f4df91da2bf9f98138cfcf23d2aa. Private AS-12 RomWBW evidence companion includes actual independent native and FAT before/cold raw snapshots, all guest transcripts, host write logs, provenance hashes, replay code, live whole-device raw verification, and rejected pilot observations. This extends the preceding cpmsim candidate, not an assessment of an engineering decision or release certification. No permanent EDR number assigned.
