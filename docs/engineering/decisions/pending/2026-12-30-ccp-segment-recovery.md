# Recover a damaged cold CCP segment from a checked alternate

Subject: Banked split CCP recovery
Category: Architecture
History: Experimental
Implementation: In progress
Assessment: Unassessed
Record: 30 December 2026, implementer trial within the approved CCP programme
Related: EDR-0811

## Context

The split loader in [PR 122](https://github.com/CPMArchives/BetterCPM-Banked/pull/122) stops indefinitely on a missing, unreadable or damaged Bank 2 segment. Its history bridge can also stop on an invalid descriptor.

## Decision

On disposable single-profile media, try a second 8 KiB file after a failed read or CRC check. Verify the same expected CRC before publishing either copy. If neither works, prompt for repair and retry. Reject a history transfer with an out-of-range span or wrapped length by disabling the local transfer and clearing the navigation position.

## Alternatives

A fixed ROM copy would require firmware changes. Restarting with a partly overwritten shell risks executing stale code. A second disk file can fail along with the first.

## Reason

Keep an independent input to the existing transfer routine without taking another RAM bank or changing storage reservations.

## Consequences

The experiment costs 8 KiB of disk space plus directory overhead per profile. File naming and update coordination remain experimental. Both copies depend on the same disk. This does not recover a failed disk, validate arbitrary history records or guarantee safe live media exchange.

## Evidence

[Trial linker](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/tools/ccp15/integrate.py), [disposable fault fixtures](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/tools/ccp15/direct.py) and [roadmap](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/docs/engineering/BANKED-1.x-ROADMAP.md). cpmsim 63K booted with a missing or corrupted primary and reached repeated retry prompts with both files missing.

[Banked PR 130 candidate](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/docs/engineering/decisions/pending/2026-12-30-ccp-segment-recovery.md)
