# Preserve driver admission policy in the split CCP trial

Subject: Banked CCP and driver integration
Category: Memory architecture
History: Experimental
Implementation: Experimental
Assessment: Unassessed
Record: 30 December 2026, implementer choice during the authorized 1.5 integration
Related: EDR-1149, EDR-1150

## Context

PR 122 reclaimed Bank 2 space by staging carriers directly in seven uniform slots. The 1.4.1 opt-in driver installer identifies large carriers by their original page range. All seven new pages precede the former threshold. The original group guard must still reject drivers to prevent hardware changes in a transaction that cannot undo them.

## Decision

For the integration build use the validated 512-byte carrier length at registration. Distinguish the unwrapped four-record single request from a multi-member group. Keep the group guard and the existing lease and resource tests. Apply the transform only to a staged copy after the release driver builder has installed its hooks.

## Alternatives

Retaining the page test would reject every driver. Applying group checks to every stream rejected a valid single RTC carrier. Removing group checks would lose the established rollback boundary.

## Reason

Uniform slots no longer encode the format of their contents. The checked length is already available during registration.

## Consequences

Driver execution must be tested on the new layout, including exhaustion and failure paths. Experimental builds remain separate from the released default.

## Evidence

[PR 122](https://github.com/CPMArchives/BetterCPM-Banked/pull/122), [driver registration](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/src/banked/drivers/register.mac), [staging](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/tools/ccp15/repack.py). Initial RTC refusal reproduced on cpmsim 63K. Developer integration checks passed on the six opt-in driver profiles with private cpmsim AUX pipes. Independent assessment remains open.

[Banked PR 130 candidate](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/docs/engineering/decisions/pending/2026-12-30-ccp-driver-layout.md)
