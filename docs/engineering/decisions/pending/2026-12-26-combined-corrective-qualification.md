# Qualify the combined corrections against the merged MMS source

Subject: Standard and Banked integration
Category: Engineering assurance
History: Accepted
Implementation: Implemented
Assessment: Unassessed
Record: 26 December 2026 · Owner authorized combined integration, qualification and reconciliation. The implementer selected the test matrix and evidence boundaries. No release or acceptance of residual risk.

## Context

The Banked base changed after the corrective branches were cut. MMS moves the batch handler and the 63K gateway. None of the corrective files directly overlapped PR #51. A source merge alone could not show that the expected core, transient commands and recovery policy operated together.

## Decision

Combine Standard #828–833 and Banked #45, #46, #48, #49 and #50 in separate local integration branches. Test both Banked memory layouts and the opt-in 63K MMS profile. Exercise the shipping disk contents separately from isolated command substitutions. Require preserved file and directory state on failed operations, including cold reads where available. Treat release identity, independent assessment and hardware evidence as separate claims.

## Alternatives

Testing each branch alone missed the stale XSUB in the seed. Testing only MMS omitted the manual 62K path. A merge directly into the release branches would have exposed unqualified combinations. A check of status alone could miss a partial file.

## Reason

A loaded command, a file present on disk and a successful build are different observations. The corrective behavior must survive the complete route from the source through the generated disk to execution.

## Consequences

**Deliberate CP/M 2.2 departures.** A failed write can no longer be accepted as successful with Ignore. A stale dirty FCB missing its directory entry still returns 03h when the random switch is repeated. Stock 2.2 accepted the repeated write in the tested sequence. The first 03h restores compatibility. Neither measure provides atomic rollback or general stale-handle detection.

The native installation interruption and historical Standard reproducibility findings remain open. Media changed behind a mounted device is unsupported. Independent reviewer disposition and hardware evidence remain separate. No permanent identifier assigned here.

## Evidence

Standard base 7eb072e2 and Banked f08b89b1 including MMS #51. The combined tests used the changed files from the PRs, pinned development inputs and local source kits. The integrated MMS runner passed 29 scenarios. Both MMS builds reproduced the same media hashes. The six RomWBW boot choices passed repeated F33/F34/F40 and maximum COM tests with both ordinary and dual-layout MMS media. The 62K fallback has no active MMS. Four cpmsim configurations passed the same three retry cases with byte-identical post-deletion disks, F13 and F37 media reset tests, exact-name read-only tests and eleven physical error trials each. Simulated Standard Model II and Model 4 passed the three retry probes, read-only checks and fault controls.

For the seed discrepancy and acceptance test see Banked #45. For the compatibility choices see Standard #829 and #832 and Banked #46 and #49. Input-cancellation and pending-key evidence is in Standard #828 and #830. The read-only records are in Standard #831 and Banked #48. Keep the limits on media changes in Standard #833 and Banked #50.
