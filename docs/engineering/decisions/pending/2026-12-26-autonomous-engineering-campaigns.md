# Group engineering work around agreed outcomes

Subject: BetterCP/M family
Category: Engineering process
History: Accepted
Implementation: Implemented
Assessment: Unassessed
Record: 26 December 2026 · Owner approved this workflow for all BetterCP/M projects.

## Context

Repeated approvals for individual checks slow work and fragment the evidence. Large campaigns can also hide gaps if completion is measured only by elapsed time.

## Decision

Establish objectives, constraints and acceptance criteria first. Proceed autonomously within that authority, group related work and verify the results. Record decisions continuously under EDR-0861. Report at meaningful milestones and consult the owner on consequential architectural choices, conflicts and unexpected findings requiring judgment.

## Alternatives

Per-test approval adds delays even for routine work. Unbounded delegation could silently reduce coverage or change scope. Both were rejected.

## Reason

Shared fixtures and grouped verification reduce repeated setup while retaining explicit engineering accountability.

## Consequences

Report exclusions, failures and unverified claims. Authority for releases, merges and risk acceptance remains separate. Apply the same working convention on Standard main and 1.x and Banked main.

## Evidence

See the working convention in AGENTS.md in CPMArchives/BetterCPM and CPMArchives/BetterCPM-Banked. The grouped release assessment informed this process choice. No specific throughput improvement is guaranteed.
