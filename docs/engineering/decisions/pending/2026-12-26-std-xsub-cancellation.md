# Cancel the pending Standard job on XSUB failure

Subject: Standard 1.x SUBMIT and XSUB
Category: Compatibility and recovery
History: Proposed
Implementation: Experimental
Assessment: Unassessed
Record: 26 December 2026 · Owner authorized corrective work. Implementer proposes the mechanism.

## Context

The CCP dispatched a line intended for Function 10 when activation failed and the operator supplied keyboard input. EDR-0817 covers a matched provider. The complementary missing-provider case must stop the queue before another program runs.

## Decision

On invalid arguments or installation failure, consult the Standard CCP_SUBACTIVE byte at 004Ah and only act on a submitted command. Follow the PIP convention for the reserved A0 queue. Preserve the user, use an explicit drive, check for a present writable queue and warn on a detected refusal. Keep ordinary return and already-present behavior.

## Alternatives

Clearing every warm start breaks working procedures. The Banked private failure signal did not cancel the job on Standard 1.4.1. Changing resident dispatch would require coordinated system upgrades. The transient solution follows the existing queue contract.

## Reason

Cancellation belongs before the error message can be interrupted. A targeted change in XSUB works with the released CCP and requires no resident allocation.

## Consequences

The test COM grows from 983 to 1129 bytes. Recheck media packing and tight workspace limits before release. Keep the page-zero flag synchronized with the CCP. Read-only or failing media can still prevent cancellation. The warning is not a guarantee of recovery. Pending Ctrl-C outside XSUB remains a separate investigation.

## Evidence

See tools/test_xsub_cancellation.py and src/utilities/pip.mac. Private Standard 1.4.1 cpmsim trials covered missing and incompatible providers, invalid syntax, user 3 and successful input. Model II and Model 4 ran guest code with simulated sectors and console for missing and matching providers. No hardware or release qualification is implied.
