# Recording BetterCP/M decisions

[Search the family register](https://cpmarchives.github.io/BetterCPM/decisions.html) · [EDR-0861](https://cpmarchives.github.io/BetterCPM/decisions.html#EDR-0861) · [Canonical records](https://github.com/CPMArchives/BetterCPM/tree/main/docs/engineering/decisions/accepted)

## While developing

Record a decision when knowing why it was made could change a future design, compatibility judgment, test or release. For example, selecting a retry limit deserves an explanation. Fixing a typo seldom does.

1. Check existing decisions and pending work in [Standard main](https://github.com/CPMArchives/BetterCPM/tree/main/docs/engineering/decisions/pending), [Standard 1.x](https://github.com/CPMArchives/BetterCPM/tree/1.x/docs/engineering/decisions/pending) and [Banked](https://github.com/CPMArchives/BetterCPM-Banked/tree/main/docs/engineering/decisions/pending).
2. Copy [CANDIDATE.md](CANDIDATE.md) into this branch's pending directory. Use a unique name such as `2026-12-25-model4-reader.md`. Fill in every section. Remove all TODO text. Metadata uses one line per field. Use plain paragraphs under level-two headings. Each reference like EDR-0003 must exist.
3. Commit the candidate with the work. A pull request adding or updating a record meets the automated declaration check. Otherwise put a line like `EDR review: EDR-0003` in the pull request body. Multiple IDs may be comma separated. If no decision was involved, use a specific explanation such as `EDR review: none - Corrected spelling in the installation guide.`
4. Run `python3 tools/decisions.py check` and `python3 tools/test_decision_register.py`. Standard main validates its own records. Other branches and Banked read the public family index. A failed lookup leaves the check incomplete.

A discussion without a code change can submit a candidate alone. A conversation without repository access should deliver the completed candidate to the project owner for intake. Checks cannot see unsubmitted conversations.

## Consolidation

The assurance editor reviews all three queues, compares the decision question, release, platform, authority and evidence, and checks whether the change is new, a refinement, a reversal or another account of an earlier decision. Resolve conflicts with the owner. Record new clarifications under their actual dates.

Only in BetterCPM on main, copy a reconciled candidate to `accepted/EDR-NNNN.md`, use the next unused number and begin the title with `# EDR-NNNN — ` followed by the title. For duplicates, update the existing record instead. Link the candidate at its immutable source commit in Evidence. Add a Related field for dependencies or supersession. Preserve prior reasoning and leave a redirecting record at every retired ID. Never recycle a number. The accepted directory means admitted to the historical register, not approved for production.

Run `python3 tools/decisions.py build` and commit the generated register.json and website/decisions.html with the Markdown. Review the diff. The public page is rebuilt during Pages deployment. The two releases share one permanent sequence. After the central merge, remove the pending file in its own branch and cite the destination EDR in that pull request. Explain exclusions in the closing change and retain the source in Git.

## Status and evidence

- History may be Recorded, Proposed, Accepted, Rejected, Deferred, Planned, Experimental or Superseded.
- Implementation may be Not established, Unimplemented, In progress, Partial, Implemented, Reported implemented, Experimental, Removed or Not applicable.
- Assessment may be Unassessed, Under review, Supported, Questioned or Reconsideration recommended. When reviewed, add an `## Assessment evidence` section and cite the independent report, date, reviewer, revision and limits. Retain earlier assessments.

The first 860 public records were imported from the published register. Missing historical sections remain missing. Later records require context, decision, alternatives, reason, consequences and evidence. No private source material belongs here.

## Oversight

Engineering decisions runs on pull requests, main and 1.x pushes, tags, release publication and Mondays at 01:23 UTC. Inspect the Actions job summaries. The eight-day lookback deliberately overlaps. It lists first-parent commits and checks associated merged pull requests. Review changes without a record first, then sample the explanations and cited decisions. Standard main also examines origin/1.x and lists both satellite queues. Banked reviews its own commits. The process flags omissions for a person to investigate.

Before a release run the Engineering decisions workflow manually with release_check selected, or run `python3 tools/decisions.py release`. Use Standard main for the family check. Outstanding candidates fail that check. Tag and release events are backstops and cannot undo publication. Use `python3 tools/decisions.py report` for an on-demand review with the authenticated GitHub CLI, full history and up-to-date remote refs. No workflow automatically approves a decision or a release.
