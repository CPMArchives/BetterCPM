# Qualify sparse allocation, random address range and exact missing-data status separately

Subject: Family-wide filesystem acceptance
Category: Engineering assurance and compatibility
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 25 December 2026 · Standard 1.4.1, Banked 1.1 and matched stock DRI CP/M 2.2 · Implementer-selected elaboration of owner-approved AS-10 with continued stock baseline
Related: EDR-0860

## Context

Prior file-lifecycle tests established Standard F33 absent-extent code discrepancy, not sparse allocation or Function 40. Dense-file decoding cannot qualify holes, and virtual size differs from on-disk allocation. Owner directs continued exact stock comparator and consolidated defect handoff.

## Decision

Use independent sparse block-slot/extent RC model with explicitly defined and undefined record bytes, nonzero old media/free space and independently fabricated sparse read-only inputs. F40 zeroes newly allocated block including beyond EOF, not already allocated blocks or whole intervening gaps; F34 untouched bytes unspecified. Test fresh/live FCB writes across groups, S2 transitions and R=65535, F35=65536 and multiple invalid R2 addresses. Read present data, present group with zero slot, absent group on fresh Open. Compare exact status, content/R field, raw ownership, unrelated physical bytes and cold restart. Upon discovery of shared FF-vs-01 discrepancy, add independent F20 read-only control with explicit CR. F20 exact 01 is stock comparator only, as the manual permits nonzero. Log defect scope separately from data integrity and don't patch production here.

## Alternatives

Treating every nonzero result as equivalent hides explicit F33 contract defects. Requiring every sparse hole to be zero would impose different contract, requiring F34 unspecified bytes or physical block allocation numbers to match stock would conflate legitimate differences. Only using product-written files risks a writer and reader agreeing on incorrect encoding. Do not blanket-map carry failures to 01/04, since invalid maps and physical errors need distinct handling.

## Reason

DRI CP/M manual section 5.2: 01 unwritten data, 04 absent extent and 06 for R2 overflow, F40 new allocated block only. Exact reference results and immutable source corroborate shared mapping-hole issue without demonstrated damage. Banked adapter already handles absent group 04, Standard #824 persists. Shared read core routes zero-map and invalid-map failure to FF. Coordinate correction between editions after assurance; preserve actual physical error signals.

## Consequences

220/220 integrity outcomes, 132/220 exact stock comparisons. Standard 436 FF/01 F33 observations across 32 cases, 313 per Banked profile across 24 cases; Standard 708 additional FF/04 in 40 cases. 20 F20 FF/01 stock differences not separate documented violations. Filed Standard #825, Banked #25 linked #824; #823 remains open. 20 Banked DRI988 combinations NOT RUN. All 330 F34 and 616 F40 writes pass, 406 new blocks with surviving zero records, 6,266 zero records including 1,142 outside EOF, 44 actual max-file cases and 22 fabricated max fixtures. 616 out-of-range 06 observations including 264 dedicated invalid operations; 1,540 size checks pass. 35/40 raw groups identical; five MM800 placement only differences, no logical/ownership deviation. Retain artifacts/defect register and separate remediation handoff. No production changes, permanent ID or self-assessment.

## Evidence

Checkpoint 10: 198 primary plus 22 supplemental cases, 440 clean shutdowns/raw audits, 66 read-only unchanged, 19,710 observed statuses, 6,782 defined guest byte matches, 748 unspecified byte observations, 11 negative oracle tests. Original DRI CCP/BDOS SHA-256 37466378becdd8dc931cb3a42c336c0fc436722f1b82d9ca1016ac7fd448d25c verified in twelve reference boot images; 22 runtime/geometry identities verified. Standard source https://github.com/CPMArchives/BetterCPM/blob/81fcc62d9cb38b133567e9ddc9a74ac65e816b8c/src/bdos/unified.mac#L1595-L1636 and https://github.com/CPMArchives/BetterCPM/blob/81fcc62d9cb38b133567e9ddc9a74ac65e816b8c/src/bdos/unified.mac#L2096-L2128 ; Banked adapter https://github.com/CPMArchives/BetterCPM-Banked/blob/77b757ac574e30402049f25d9dee9be3be002607/src/banked/bdos.mac#L38-L47 and shared mapping https://github.com/CPMArchives/BetterCPM-Banked/blob/77b757ac574e30402049f25d9dee9be3be002607/src/bdos/unified.mac#L2027-L2059 . Issues https://github.com/CPMArchives/BetterCPM/issues/825 and https://github.com/CPMArchives/BetterCPM-Banked/issues/25 ; related https://github.com/CPMArchives/BetterCPM/issues/824 . Full report, defect-register snapshot and evidence archive retained separately.
