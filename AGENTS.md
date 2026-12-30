# BetterCP/M engineering decisions

Apply these instructions to every development session in this repository. Read
[the recording guide](docs/engineering/decisions/README.md) before consequential work.
Consult the [family register](https://cpmarchives.github.io/BetterCPM/decisions.html)
and both editions' pending records before changing an established design.

Record a material choice as it happens. Include compatibility, interfaces, resource
limits, performance, platforms, release and test methods, alternatives rejected,
and changes of direction. Explain the problem, decision, reason, consequences,
evidence, uncertainties and who authorized what. Distinguish owner decisions,
implementer choices, experiments and proposals. Use clear English. Never publish
private conversations, credentials, or local paths.

Before a milestone, pull request, handoff or release, check the work for missed
decisions. For a new choice, copy CANDIDATE.md into docs/engineering/decisions/pending/
under a unique descriptive slug. Commit it with the work. For an unchanged decision,
cite its EDR. Otherwise explain why no new decision was needed. Include that
disposition in the pull request. Routine changes need no new record.

Do not assign permanent EDR numbers unless acting in the designated Engineering
Assurance role responsible for central consolidation under EDR-0861. In that
role, assign permanent IDs only in CPMArchives/BetterCPM for main. All other
threads submit unnumbered candidates. This authority does not approve product
mergers, publication or changes to assessment status.
Preserve old IDs and record reversals. Keep historical status, implementation and
independent assessment separate. Never mark your own work independently assessed.
Run python3 tools/decisions.py check before submission and use the release check
before publishing a release. Never edit generated register files directly.

## Working across BetterCP/M projects

Agree on objectives, constraints and acceptance criteria up front. Reuse what
the owner has already established. Within that scope, proceed autonomously
through investigation, implementation when authorized, testing and verification.
Group related work into campaigns, reuse validated fixtures and run independent
checks concurrently where practical. Preserve the agreed depth of review and
report gaps, failures and assumptions alongside successful results.

Record consequential decisions as they occur under EDR-0861, including those
made during discussion and feasibility work. Report at significant milestones
and completion. Consult the owner when a consequential architectural choice,
conflicting requirements or an unexpected finding needs their judgment.
Continue independent work while the decision is pending. Routine steps and
subdivisions of an agreed task need no separate approval. This convention
does not expand authority to merge, release or accept residual risk.
