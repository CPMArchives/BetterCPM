# Check for a pending cancellation key before Standard prints the prompt

Subject: Standard 1.x CCP submitted commands
Category: Compatibility and recovery
History: Proposed
Implementation: Experimental
Assessment: Unassessed
Record: 26 December 2026 · Owner authorized corrective work. The implementer selected the pre-prompt check.

## Context

Cooked prompt output can consume Ctrl-C and warm boot before the existing post-echo check sees the byte. The next queued command then runs. A normal pending key is preserved by the output path and reaches the check.

## Decision

When returning from a submitted command, test Function 11 before prompt output. Confirm that a queue remains on A0, cancel through the existing CCP path and consume the key with Function 6. Leave interactive input alone after the last record. Retain the post-echo check for later input.

## Alternatives

Cancelling every warm start breaks submitted programs that return normally. Changing all cooked Function 10 interrupts also changes application behavior that the original CP/M control exhibited. A host delay alone was too sensitive to simulator scheduling to serve as a regression test.

## Reason

The distinction is between a pending key on command acquisition and a byte already consumed by an application. Keep these cases separate as in EDR-0788.

## Consequences

The extra status check is confined to the submitted path. A pending key requires a queue lookup. The old active byte is insufficient by itself because the previous command can be the last one. Timing during later output and failures deleting an unwritable queue are separate concerns.

## Evidence

See tools/test_submit_pending_key.py. A guest waits for pending status before jumping to zero. On the control Standard ran both markers after Ctrl-C. The candidate stopped both markers for Q and Ctrl-C and retained normal warm continuation and final-record typeahead on cpmsim. Model II and Model 4 checks covered boot and installation with simulated console and sector I/O, not timed keyboard delivery.
