# Preserve the Standard caller position when an extent cannot be activated

Subject: Standard 1.x BDOS record access
Category: Compatibility and recovery
History: Proposed
Implementation: Experimental
Assessment: Unassessed
Record: 26 December 2026 · Owner authorized corrective engineering. The implementer selected the cursor preservation mechanism.

## Context

A missing extent returned FFh. Changing the status alone left a more consequential failure. After reading record 0 of a sparse file with record 74 present, seeking record 512 twice returned record 0 data on the second attempt. The failed activation had combined the requested EX with the old allocation map and a nonzero RC. The same-extent shortcut then accepted this inconsistent FCB.

## Decision

Return 04h for an absent random-read extent. Save EX, S2 and CR before changing the cursor and restore them on a failed activation. On a dirty random transition save after successful Close so the clean state is retained. Share the restore path with sequential rollover. Use the three-byte candidate record otherwise reserved for Functions 35 and 36. These size operations do not run inside the extent lookup. Treat an unallocated block below EOF as status 01h. Preserve FFh for a malformed mapping and 06h for range errors.

## Alternatives

Changing only FFh to 04h failed the retry test. Invalidating only RC would leave the previous map attached to a new extent. A full FCB shadow would consume more resident storage. Local error branches and smaller record calculations provided room without shortening the private stack.

## Reason

A retry must consult the intended extent and leave DMA alone on failure. A logical Close lookup failure already exits through UB_BAD and UB_RETA, which restore the public caller stack without resuming the helper. Adding an ordinary return check there would miss the actual exit.

## Consequences

Preserve the private stack and state offsets. Recheck the scratch lifetime if extent lookup ever calls size services. A dirty FCB deliberately invalidated by deleting through another FCB stopped both a random switch and sequential rollover. The original candidate returned FFh on that switch where the reference returned 03h. The [subsequent owner decision](2026-12-26-std-stale-fcb-retry.md) restores 03h on the first attempt and deliberately departs from CP/M 2.2 by refusing the retry with 03h. Physical write recovery is tracked separately in Standard PR #832.

## Evidence

See Standard issues #823, #824 and #825, tools/test_random_status.py and the grouped-extent, write-boundary, Make, full-directory and random-decoder tests. Standard cpmsim and simulated Model II and Model 4 returned 01h for the hole and 04h twice for the absent extent. The DMA sentinel survived. Stock CP/M 2.2 was compared on the valid sparse sequence. The deliberately malformed allocation map is a separate BetterCP/M guard test. The model checks use simulated sector and console transfers.
