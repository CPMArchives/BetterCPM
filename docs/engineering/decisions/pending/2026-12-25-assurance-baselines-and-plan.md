# Freeze released baselines and authorize the independent assurance plan

Subject: Family-wide
Category: Engineering assurance
History: Accepted
Implementation: In progress
Assessment: Unassessed
Record: 25 December 2026 · Standard 1.4.1 and Banked 1.1 · Project owner approved the proposed baselines and assurance plan
Related: EDR-0860, EDR-0861

## Context

The retrospective assessment required fixed released software identities and a risk-led plan before substantive review could begin. Prior release qualification and recovered engineering decisions are relevant evidence but neither establishes independent assurance. Ordinary development may continue on separately identified revisions.

## Decision

The project owner approved the proposed assurance plan and the two released baselines: Standard v1.4.1 at 81fcc62d9cb38b133567e9ddc9a74ac65e816b8c and Banked banked-v1.1 at 77b757ac574e30402049f25d9dee9be3be002607. Begin the independent assessment with requirements and evidence review, prioritizing storage integrity and installation, then execution, memory, service state and compatibility, revising priorities when evidence warrants. Use independent acceptance criteria, identified configurations and isolated test media. Approval does not authorize production remediation or a qualification declaration.

## Alternatives

Assessing moving development branches would make evidence difficult to reproduce. Assessing only one edition would miss variant-specific guarantees. Repeating all prior tests without auditing their applicability would discard useful evidence. The approved plan selects fixed release sets and reuses evidence only when its applicability is established.

## Reason

The approved approach preserves identifiable artifacts and permits ongoing development. Storage integrity deserves early examination because unnoticed damage can have disproportionate consequences. This is an initial risk-based ordering, not a prejudgment of defects in either release.

## Consequences

Keep historical, implementation and independent assessment status separate. Findings must identify revision, configuration, evidence, confidence and scope. No result is transferable to an unexamined release or platform merely because source is shared. Corrections and residual risk require separate disposition and authorization.

## Evidence

[Standard release tag](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.4.1) and [Banked release tag](https://github.com/CPMArchives/BetterCPM-Banked/releases/tag/banked-v1.1) identify the proposed release sets. The tag commit identities and released asset digest metadata have been compared against the prior reconnaissance manifest (11 Standard and four Banked entries match). The project owner approved the plan on 25 December 2026. Full archive download verification, independent runtime checks and qualification remain outstanding.
