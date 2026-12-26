# Use independent full-record readback as the storage-integrity acceptance oracle

Subject: Family-wide
Category: Engineering assurance and storage
History: Proposed
Implementation: Partial
Assessment: Unassessed
Record: 25 December 2026 · Standard 1.4.1 and Banked 1.1 · Independently proposed test method within the owner-approved assurance plan
Related: EDR-0860

## Context

A file can have the expected length and directory visibility while some records are unreadable or wrong. Reading the same activated FCB immediately after a write can mask errors in extent metadata or cache lifetime. Disk geometry also changes the applicable allocation and directory-entry boundaries.

## Decision

Propose independently generated binary records and guard files, explicit successful BDOS write and close checks, fresh FCB reopening, full sequential readback and EOF, and an independent host-side extraction and byte comparison after an orderly restart. Derive extent, allocation and physical-sector boundaries from the actual supported disk geometry. The initial focused probe distinguishes a rewrite of an existing 257-record file from sequential creation followed by random rewrites in the order 129, 127 and 128 using the same activated FCB. Treat this as focused evidence rather than comprehensive qualification.

## Alternatives

A directory listing, computed size or same-FCB readback cannot establish persisted content. Utility smoke tests remain useful but are not the sole oracle. Exact whole-image identity is inappropriate when allocation addresses and unused bytes are unspecified; compare allocated content, unrelated records and appropriate protected boundaries instead.

## Reason

The independent reviewer derived core requirements from the Digital Research CP/M Operating System Manual, July 1982, chapters 5 and 6, before examining the implementation. The method covers ordinary successful operation and separates historical CP/M contracts from proposed stronger assurance coverage. Arbitrary interruption, transactional rollback and power-loss durability are not assumed.

## Consequences

Tests require sacrificial media, identified disk geometry, independently checked initial contents and a clean restart. The focused probe does not by itself establish failure recovery, all geometries, all file operations or hardware durability. A self-test of the acceptance harness cannot establish product behavior.

## Evidence

The external reference defines record operations and Close, including directory-code success values. A standalone test kit has been generated with a writer, a same-FCB create-and-rewrite variant, independent expected binary fixtures, guest verifier and host comparison. Mock-level positive and negative self-tests pass. The focused probe was then executed on checksum-matched published Standard 1.4.1 and Banked 1.1 cpmsim packages (both 62K and 63K guest profiles), using the packaged host runtime built on Linux. All six release cases passed both guest readback and independent raw-image comparison, including after clean shutdown and cold restart. Both cases using the checksum-matched published Standard 1.4 negative control failed with the incorrect grouped-extent record count (EX=1, RC=1 instead of RC=128), despite writer success and intact physical payload. Evidence is retained in Engineering Assurance Checkpoint 02. Coverage is limited to the selected EXM=1 geometry, ordinary dense files and clean restarts. Reference CP/M execution and the broader assurance matrix remain outstanding. The test method remains a proposal pending consolidation and independent assessment.
