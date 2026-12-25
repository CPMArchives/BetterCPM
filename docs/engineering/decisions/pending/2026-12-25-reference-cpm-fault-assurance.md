# Isolate inherited CP/M error semantics with a geometry-matched reference

Subject: Family-wide storage compatibility
Category: Engineering assurance and reference qualification
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 25 December 2026 · Standard 1.4.1, Banked 1.1 and CP/M 2.2 reference · Owner-authorized comparison; implementer-selected control variables
Related: EDR-0860

## Context

The prior physical fault tests established false successful status following Ignore, and different outcomes at implicit extent transitions. A comparison with the original CP/M interface is needed to separate inherited limitations from BetterCP/M implementation differences without conflating BIOS retry or directory checksum policy.

## Decision

Keep the stock Digital Research CCP and BDOS bytes from the pinned upstream z80pack CP/M 2.2 distribution unchanged. Adapt the independent reference CBIOS only for the same physical 256-byte and logical EXM=1 disk geometry, and control directory checksum size and physical retry count independently. Reuse identical fault fixtures and independently check raw images and cold guest reads. Treat the reproduced application outcomes as compatibility evidence, and separately record differences in allocation metadata. Do not infer that better or worse physical recovery follows solely from matching status.

## Alternatives

Unmodified IBM3740 stock BIOS cannot reproduce the grouped-extent geometry. Comparing different media would confound extent outcomes. A replacement BDOS would not supply reference evidence. A geometry-adapted CBIOS retains the relevant original BDOS semantics but does not establish stock vendor BIOS behavior, so the adaptation and retry settings must be disclosed.

## Reason

The matched fixture isolates the relevant BDOS behavior. Two one-byte-only differences in the reference boot images independently isolate retry and CKS settings, preventing a BIOS policy from being mislabeled as an introduced BDOS defect.

## Consequences

The explicit reference CBIOS adapter is Linux cpmsim-specific with uncached physical-sector read-modify-write. The comparison covers one media geometry, no-transfer syscall EIO and clean restart, not partial writes, power loss or all BIOSes. Preserve distinct findings on inherited Ignore, platform automatic retries and BetterCP/M allocation metadata. No production change or new default recovery policy is approved.

## Evidence

Engineering Assurance Checkpoint 04 compares unchanged 5,632-byte CCP/BDOS segment from z80pack commit 91fd28eb04e675c2127df88ed3f40675e15282e2. All 60 reference fault cases completed, with initial target images byte-identical to Checkpoint 03, all 15 fault-free controls passing, all 45 injections witnessed, unrelated files and reserved tracks preserved, and clean cold snapshots identical. All six additional AS-04 reference controls passed. Stock DRI reproduced every observed application-level Ignore behavior under matched CKS; one-byte CKS intervention reproduced R/O versus continuation difference. Earlier allocation-map publication in BetterCP/M left additional blocks recorded beyond the failed metadata length, unlike DRI; impact is open. The Standard logical Close FF return path remains distinct and unproven under valid workloads. Retry variation is a BIOS policy; historical CBIOS guidance favors retries, not a new BDOS defect. Reference distribution provenance, source diffs, logs, raw images and limitations retained in assurance evidence.
