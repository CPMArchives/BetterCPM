# Separate ordinary mixed I/O from logical-extent transition observations and qualify reciprocal append

Subject: Family-wide filesystem acceptance
Category: Engineering assurance and compatibility
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 25 December 2026 · Standard 1.4.1, Banked 1.1 and stock DRI CP/M 2.2 · Implementer-selected AS-05/06 extensions to owner-approved continuing stock comparator
Related: EDR-0860

## Context

Checkpoint 05 identified a stock sequential read-to-write boundary refusal independent of resource exhaustion; Checkpoint 07 identified an S2 high-bit difference in otherwise identical trailing empty extents. Neither demonstrates a newly introduced functional defect. Typical random-to-sequential and sequential-to-random access and append must be qualified independently of observational historical transitions.

## Decision

Extend the independently instrumented four-geometry AS-05/06 tests to five mixed sequential/random transition directions, checking exact record bytes and EOF, all three random pointer bytes, Function 36 absolute sequential position, Function 35 file size and interleaved guard FCB state, plus old EOF append via explicit sequential positioning or prior-record write-to-write rollover and actual Function 35 random append. Use matching reference CBIOS configurations with original DRI CCP/BDOS unchanged and require actual high S2/word allocation for high cases. Isolate the same-FCB sequential read-to-write boundary in observational tests, including block, logical and physical boundaries, existing and EOF next extent and no-Function-36 controls; keep clean refusal distinct from successful write. Use actual eight previously emitted divergent raw image pairs; insert probes only into free slots/blocks without altering any existing entries and run separate sequential and random mutation clones on the other implementation. Preserve existing block ownership and original trailing slot/flag; no requirement to normalize unused flag bits absent a functional problem.

## Alternatives

A read-only compatibility test cannot establish mutation behavior. Artificially changed S2 bits or regenerated equivalent files lose original provenance; a same-FCB read-to-write switch conflated with append failure or exhaustion would misclassify the historical limitation. Comparing raw images alone cannot distinguish legal flag differences from actual data loss. Require both guest and host views, clean restart and measured original allocation maps.

## Reason

The independent guest cursor and raw-media tests narrow the DRI refusal to logical extent rollover, including inside a grouped physical extent, while normal random/sequential and aligned append succeed. Direct reciprocal mutation of the actual images confirms functional compatibility of the observed S2 difference for these paths; a second, opposite flag disparity during sequential append establishes path dependence rather than a blanket implementation flag policy.

## Consequences

528/528 cases satisfy integrity criteria (332 normative primary, 108 observational, 88 reciprocal), with 36 explicit DRI refusals classified as refusals rather than successful writes. BetterCP/M succeeds on all observational paths; no production fix required for the historical behavior. S2 reciprocal mutation succeeds within tested direct-BDOS scope, not a universal third-party utility compatibility guarantee; keep raw flag difference recorded without speculative normalization. Banked DRI988 remains NOT RUN as format binding is unadmitted. No new demonstrated functional defect, no change to production, no permanent EDR ID. Physical Ignore, failed publication/reclamation and prior Standard Close-status investigation remain open.

## Evidence

Engineering Assurance Checkpoint 08: 1056 clean shutdowns and independently revalidated raw snapshots, 944 changed targets retain their prior blocks, all 190 same-size overwrite maps unchanged, 68 read-only or refused media bit-identical to initial, 90 actual high-S2 cases/54 actual MM800 high-word cases, nine negative oracle checks rejected. All 48 BetterCP/M exploratory writes succeed; of 60 stock controls 24 succeed and 36 return 01h on extent rollover, including six grouped logical cases with Function 36 and six without. All 88 cross-family mutation cases append four records and overwrite preceding last record, reuse original trailing slot and allocate exactly one block; preserve incoming S2 flag; all 16 paired result groups still differ only by original flag bit. In 12 ordinary sequential append groups the only raw difference is opposite S2 high flag on new populated extent; 58/82 primary groups entirely identical; remaining 12 groups reflect explicit stock refusal vs successful write. No functional S2 disparity shown. Reference original CCP/BDOS SHA-256 37466378becdd8dc931cb3a42c336c0fc436722f1b82d9ca1016ac7fd448d25c. Archive exact fixtures, original producer images, final snapshots, logs and rerun machinery. Self-assessment not asserted.
