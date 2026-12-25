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
