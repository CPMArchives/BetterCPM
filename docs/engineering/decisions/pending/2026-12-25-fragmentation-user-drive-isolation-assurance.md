# Force fragmented allocation and compare user and drive isolation with stock CP/M

Subject: Family-wide filesystem acceptance
Category: Engineering assurance and compatibility
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 25 December 2026 · Standard 1.4.1, Banked 1.1, CP/M 2.2 reference · Owner-approved continued stock comparator; implementer-selected fixtures and CBIOS control
Related: EDR-0860

## Context

A passing ordinary file read does not show that allocator ownership remains correct when multiple activated FCBs compete for fragmented space, equal names appear in separate users, or explicit FCB drive and selected drive differ. A filesystem test must distinguish a newly introduced defect from stock behavior and respect published media-write restrictions.

## Decision

Retain the unchanged DRI CP/M 2.2 CCP/BDOS comparative baseline through the assurance assessment, as the owner approved. For AS-08 extend the prior matched CBIOS by one independently configured CCS drive C with its own allocation/checksum scratch and DPH while retaining the CCP/BDOS bytes, retry/CKS settings, and B geometry. Use deterministic independently seeded multi-user images with persistent even-block allocation anchors to force non-contiguous ownership; isolate a three-free-block deletion/reuse fixture. Interleave writes through two active FCBs, exercise exact user-scoped search, rename, delete and recreate, mixed explicit-target and selected-neighbor drive access, and compare fresh-FCB byte and EOF checks plus every live file and allocation ownership on raw images after shutdown and cold restart. Measure actual fragmentation and old-block reuse rather than stipulating an allocator's exact choices. On published Banked cpmsim, perform reciprocal one-writable/one-read-only mounted-drive sessions; separately run two-writable-drive cases on Standard and the DRI reference. Do not patch the host write restriction or claim an untested Banked configuration.

## Alternatives

A nominally fragmented host file does not imply fragmented CP/M allocation. Free-space estimates do not establish block ownership or actual reuse; one current-user listing cannot prove namespace isolation. Same-name operations only on the selected drive would miss incorrect explicit-drive routing. Forcing a second Banked writable image through a modified emulator would disqualify release evidence; mixing A system geometry with B would confound the matched comparison. Boot-only controls distinguish startup scratch writes from unintended data-drive effects.

## Reason

The two independent views (guest BDOS calls and raw multi-user image decoder) check both logical namespace and physical ownership. Deliberately occupied even blocks force fragmented extents, and three remaining free blocks force reuse after deletion. Independent C reference geometry preserves the source of historical semantics, while reciprocal drive roles test each target without violating the released Banked policy.

## Consequences

The resulting evidence establishes bounded ordinary dense-file invariants on CCS EXM=1 B/C media, user areas 0, 1 and 15 (missing user 2), and selected cpmsim configurations. It does not qualify every user, geometry, FAT-hosted image, simultaneous multiple writable Banked mounts, media swaps/slices, physical errors or interruption. No new production policy or correction selected. Stock comparator continues; the earlier physical fault and Close-status investigation is not closed.

## Evidence

Engineering Assurance Checkpoint 06: 64/64 executed cases (60 common plus four simultaneous-writable cases on Standard and DRI), 128 clean test shutdowns, 184 independent raw disk audits and seven negative oracle checks. Across the 16 scenario-volume groups the final images are byte-identical for all applicable released and reference profiles; all 48 untouched-volume snapshots match their initial media byte-for-byte. In six forced reuse cases all 17 previously owned blocks were reclaimed; two interleaved targets have 18 and 17 non-adjacent allocation runs. In all six boot-only controls, each profile's final A image matched every corresponding case; BetterCP/M startup leaves deleted submit-file residue but it is not caused by test operations. The B/C-adapted reference preserves upstream CCP/BDOS SHA-256 37466378becdd8dc931cb3a42c336c0fc436722f1b82d9ca1016ac7fd448d25c. Retain fixtures, actual raw snapshots, logs, source/BIOS diffs and verification. No permanent ID assigned.
