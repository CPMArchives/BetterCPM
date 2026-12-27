# Prove file lifecycle and reclaimed ownership separately from random-read status conformance

Subject: Family-wide filesystem acceptance
Category: Engineering assurance and compatibility
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 25 December 2026 · Standard 1.4.1, Banked 1.1 and matched stock DRI CP/M 2.2 · Implementer-selected elaboration of owner-approved AS-01/07
Related: EDR-0860

## Context

Shorter same-name replacement may leave old records visible, stale active extent entries, or unreclaimed allocation/directory resources. Successful rejection of an out-of-file read proves no stale record was returned, but not conformance with the documented BDOS status contract. Prior reciprocal S2 reads and append tests did not test deletion of the empty trailing entry.

## Decision

Test supported Delete+Make+Write+Close with fresh FCBs, absent Open/Search/Delete, empty versus one-record files, repeated same-name replacements and endpoints just before/at/after block and extent boundaries, including old high-S2 targets on larger admitted geometries. Use independent complete byte/EOF/Function 35 and raw ownership checks, rejecting successful reads beyond replacement EOF. Test resource reuse with initially zero free blocks and slots; split a three-entry old file into one-record replacement and second 2*physical-group−1 record file, forcing every old block and directory entry to be reclaimed. Perform both immediate and cold-restart recovery, measure actual intermediate and final counts. Perform reciprocal deletion/recreation of previously emitted S2-divergent images, never artificially normalize their bits. Separate nonzero tail-read integrity criterion from documented Function 33 A status; independently control for deletion and allocation by testing undeleted empty and one-record files and compare exact reference/Banked/Standard statuses and immutable source. Retain old target free blocks as permitted changed records rather than claim secure deletion.

## Alternatives

Free-space arithmetic alone does not prove reuse; force exact resource exhaustion with unrelated fillers. Recreating on regenerated images loses source provenance, and only observing sequential EOF could miss random stale-record exposure. Treating every nonzero return as API equivalence hides documented error-code defects. Conversely, treating one erroneous status as corrupted data or 316 distinct defects conflates different acceptance dimensions. Do not make an unqualified status remapping patch during independent assessment.

## Reason

The two-view guest and raw oracle establishes normal lifecycle and allocation reclamation, and isolates a Standard-specific FFh rather than 04h discrepancy on unwritten extent reads independent of replacement. Stock and Banked return documented codes. In Standard 1.4.1 UB_RREAD maps activation carry to UB_BAD (FFh). Preserve the defect investigation and future regression gate without changing production during assurance. Actual prior S2-origin images can be deleted and recreated successfully; the one-byte residue remains only in a deleted slot and is not an active extent.

## Consequences

370/370 integrity cases pass; 316 wrong Function 33 statuses in 40 Standard cases are one confirmed interface nonconformance, tracked separately in issue #824, not a full compatibility pass. All 44 forced reclaim and 44 reciprocal mutation cases pass scoped integrity; no stale successful read. Banked DRI988 is not admitted (38 combinations NOT RUN). Test invalid startup attempts preserved and retried after improving startup qualification; negative oracle corrected to use a block unused at both endpoints. No production patch, hardware, secure erase, fault recovery or interruption qualification. Continue AS-10 exact sparse/zero-fill/record-range contract assessment. No permanent ID or independent self-assessment.

## Evidence

Checkpoint 09: 326 primary and 44 reciprocal cases; 762 clean shutdowns/raw audits including 22 midpoint snapshots; all 44 fully occupied reclamation cases return to zero free blocks/slots with exact reuse (1260 block and 132 directory slot instances). 3772 tail-read observations all reject; 3640 independently classified statuses, 3324 conform, 316 Standard FFh instead of 04h. Separate 22 undeleted controls: Standard 32 erroneous 04-target reads, 144 comparator correct, all 132 unwritten-record reads 01h. Exact source https://github.com/CPMArchives/BetterCPM/blob/81fcc62d9cb38b133567e9ddc9a74ac65e816b8c/src/bdos/unified.mac#L1790-L1798 and issue https://github.com/CPMArchives/BetterCPM/issues/824. 52/60 primary groups identical raw; eight differ only in previously observed empty trailing extent S2 flag. All eight reciprocal paired groups differ only by old S2 residue in an E5h deleted slot. Nine negative controls rejected; original DRI CCP/BDOS SHA-256 37466378becdd8dc931cb3a42c336c0fc436722f1b82d9ca1016ac7fd448d25c. Full independent evidence archive and report retained. No production changes.
