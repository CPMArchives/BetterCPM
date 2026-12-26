# Keep storage integrity, caller compatibility and recovery evidence separate at review

Subject: Standard 1.4.1 and Banked 1.1 storage review
Category: Engineering assurance and verification
History: Proposed
Implementation: Partial
Assessment: Unassessed
Record: 26 December 2026 · Owner requested the consolidated AS-01 through AS-14 review. The assurance coordinator proposes the disposition and verification order.
Related: EDR-0860, EDR-0861

## Context

A single storage result can conceal incorrect error codes on intact media, or inaccessible records after a reported success. Checkpoints also share reference images, count different units and include exploratory operations and negative controls.

## Decision

Report three judgments for each applicable configuration. Assess visible and persistent data, exact caller behavior, and recovery at named boundaries. Link shared symptoms to both development queues. Keep the reachability of the unchecked Standard logical Close result separate from observed physical fault behavior. Require an independent rerun on the proposed correction or a documented owner disposition before retiring an applicable finding. This is a proposed review method and ordering. No code, return convention, release approval or permanent identifier is selected.

## Alternatives

An aggregate pass rate would combine incompatible denominators and hide status failures. Requiring exact stock behavior in all cases would also import its observed protection failures. Deferring all findings until every platform has been tested would delay precise corrections with repeatable examples.

## Reason

The AS-10 matrix recorded correct data in 220 groups but complete status agreement in only 132. AS-14 found complete data after explicit Close while interruption during a multi-entry Delete could leave later entries. These consequences require different tests and decisions.

## Consequences

Development can reproduce the two random-read cases independently and coordinate changes while the logical Close investigation proceeds. The owner retains the read-only diagnostic and residual-risk decisions. Retest affected releases, geometries and memory profiles separately. Historical evidence remains tied to its original software versions.

## Evidence

Standard v1.4.1 and Banked banked-v1.1. See CPMArchives/BetterCPM issues #823 through #826, CPMArchives/BetterCPM-Banked issues #25 and #26, and the AS-01 through AS-14 method records in CPMArchives/BetterCPM pull request #822. The consolidated review and edition handoffs retain the checkpoint references, limitations and verification criteria.
