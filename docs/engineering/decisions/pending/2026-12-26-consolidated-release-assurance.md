# Group frozen release checks around observable recovery

Subject: Standard 1.4.1 and Banked 1.1
Category: Engineering assurance
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 26 December 2026 · Owner approved grouped completion. Implementer chose coverage and proposed dispositions.

## Context

A returned prompt can conceal queued input, lost state or a mixed installation. Resource limits and provider mechanisms differ between editions.

## Decision

Compare a shared transient workload against CP/M 2.2. Pair batch activation and interruption with a visible command marker. Check return by RET, jump to zero and Function 0. Require correct input ownership, recovery to interactive use, continued service availability through maximum-size loads and clean refusal above the limit. Inspect service removal, terminal input, and browser behavior separately. Record unavailable controls and untested combinations explicitly.

## Alternatives

Running separate campaigns for every command would duplicate setup. Counting successful boots would miss state transitions. Waiting for future memory management would change the baseline.

## Reason

Intermediate state and a subsequent independent operation expose more failures than a startup banner.

## Consequences

Close the bounded assessment with exceptions. Recommend that a failed request for submitted input stop the pending job before another record is dispatched. The owner has not selected an implementation or accepted residual risk. Keep normal warm returns and application interrupts separate from pending-key cancellation. Applying a blanket queue clear on every warm boot would discard valid work. Compare EDR-0699, EDR-0788, EDR-0816 and EDR-0817. The capacity checks inform EDR-0047. These results do not update permanent assessments.

## Evidence

On Standard v1.4.1 cpmsim, Model II and Model 4, a missing BATCHIO produced an error yet allowed queued input to execute after manual input. The model tests simulated sector and console operations. On banked-v1.1 cpmsim, HD1K, HD512 and standalone in both memory profiles, the unsupported explicit XSUB source produced the same outcome. The default Banked form worked. A private Function 177 workspace limit reproduced the Standard consequence in a test fixture. Natural exhaustion remains unverified.

In three delayed returns per key and cpmsim configuration, a pending ordinary key stopped the queued marker throughout. A pending Ctrl-C allowed the marker and following command on Standard, unlike the CP/M 2.2 reference and both Banked profiles. Instruction-level attribution is open. See Standard src/utilities/xsub.mac and src/ccp/ccp.mac, Banked src/banked/batchinput.mac, and the final assurance campaign logs dated 26 December 2026. No release changes or hardware qualification are implied.
