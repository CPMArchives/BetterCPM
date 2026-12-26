# Test cross-release migration and live component pairing separately

Subject: Standard 1.4.1 and Banked 1.1
Category: Engineering assurance
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 26 December 2026 · Owner authorized AS-17. The implementer selected cases and acceptance criteria.

## Context

The release formats differ across generations. The Standard utilities contain a provider whose compatibility cannot be tested through a version query.

## Decision

Inventory the released legacy disks before admitting any native upgrade pair. Exercise selective read-only migration on supported media. Keep a same-release native repair with retained legacy data distinct from a cross-release system upgrade. Pair released and rebuilt components in both directions. Exercise real buffered input and confirm recovery using matching media.

## Alternatives

Treating a converted floppy as an older native release would misrepresent the supported starting point. A successful boot or help query alone would omit provider activation. Substituting rebuilt components into the frozen baseline would hide the difference under test.

## Reason

A file transfer, configuration retention and system replacement have different observable success conditions.

## Consequences

Results apply to the actual media and combinations exercised. Missing historical native release pairs cannot be qualified by inference.

## Evidence

AS-17 trial records and kit inventory for the Checkpoint 15 releases. Submitted under EDR-0861 for central consolidation.

The 1.0 through 1.0.3 release archives inspected contain floppy images. The migration checks used those images with 1.1 cpmsim. The RomWBW trials used customized 1.1 slices with legacy directory records. Nine incompatible Standard trials rejected provider activation but continued processing the job after keyboard input. A read-only version command intended as input was interpreted as a command. Separate Ctrl-C trials and cold restart trials on cpmsim gave different outcomes. Keep queue handling after activation failure open for engineering review. This record authorizes no behavior change.

The offline identity comparison used the documented contract calculation with the assembler digest in the supplied platform evidence. It accounts for the changed Utilities identifiers on cpmsim and Model II. The comparison made no edits to the binaries. Complete System image identity remains unresolved.
