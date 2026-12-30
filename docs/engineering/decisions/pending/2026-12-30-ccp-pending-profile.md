# Recover the previous CPX profile after initialization fails

Subject: Runtime CPX admission
Category: Recovery
History: Experimental
Implementation: In progress
Assessment: Unassessed
Record: 30 December 2026, implementer trial
Related: EDR-0325, EDR-0765

## Context

The release carrier preflight catches malformed packages. Actual initialization occurs later during reconstruction. The existing reverse shutdown routine correctly retires initialized modules on failure, but the saved profile can retain a failed addition and repeat the same failure on the next command.

## Decision

Trial a Bank 0 marker for the first pending append. Clear it after a successful reconstruction. If a pending package cannot be reconstructed or initialization fails, withdraw the pending suffix and retain committed names and their mutable records. Rebuild on the next dispatch without replaying the failed command.

## Alternatives

Requiring manual removal leaves the profile broken. Running initialization inside the installer would execute guest callbacks while a transient owns memory. Automatically replaying a command could repeat side effects.

## Reason

Reverse cleanup already exists. Matching the saved profile to the outcome keeps existing packages usable.

## Consequences

The pending marker is private to the matched experimental host. It is not persistent storage. Explicit removal and multiple appends before reconstruction require separate tests. External package file replacement and interrupted callbacks remain distinct problems.

## Evidence

[Initialization](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/src/ccp/ccp.mac), [reconstruction](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/src/banked/cpx-overlay.mac), [control](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/src/bios/config.mac) and [negative fixtures](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/tools/check_banked_cpx.py).

### Follow-up on interrupted initialization

A disposable package requesting BDOS warm boot during initialization left the failed candidate in the profile. CPX LIST then triggered the same abort. Mark callback entry in bit 7 of the transaction byte. On reentry withdraw the unfinished mutation before trying reconstruction again. The eight single-profile interruption trials recovered the prior inventory and retained the previous package's mutable counter. This addresses a lost callback return and does not undo external device or file writes.

[Banked PR 130 candidate](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/docs/engineering/decisions/pending/2026-12-30-ccp-pending-profile.md)
