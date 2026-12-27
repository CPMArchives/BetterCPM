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

Only Engineering Assurance assigns permanent IDs in CPMArchives/BetterCPM on main.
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

## Investigating missing or broken behavior

Before proposing a replacement, trace the behavior through the relevant
releases, decisions and source history. Identify the last verified working
build and the first known divergence, including the edition, target and
configuration. Check what was actually built and shipped. Distinguish a
regression from an incomplete port, a deliberate change or a packaging error.
Check the reason and authorization for the change. State any gaps in the
evidence rather than guessing.

Reproduce the behavior on comparable disposable fixtures where practical.
Assess restoration or reuse first. Explain any demonstrated incompatibility
that requires redesign. Record the cause, evidence and a regression test
that checks the observable result. Run that test against the affected and
corrected builds when available. Follow the decision recording rules above.
