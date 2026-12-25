# Investigate and correct confirmed inherited storage defects without unnecessary bug compatibility

Subject: Family-wide storage compatibility
Category: Engineering assurance and remediation policy
History: Accepted
Implementation: Unimplemented
Assessment: Unassessed
Record: 25 December 2026 · Standard and Banked · Owner direction, investigation and conditional remediation
Related: EDR-0860, EDR-0861

## Context

Engineering Assurance Checkpoints 03 and 04 reproduced five application-visible behaviors after ignored physical disk errors using stock Digital Research CP/M 2.2 CCP/BDOS on a matched geometry. BetterCP/M also retained more allocated blocks than could be described by the published extent length after failed directory publication. It is not yet established which residual behaviors are genuine inherited defects, intentional compatibility behavior, or consequences of BetterCP/M's earlier allocation ownership publication.

## Decision

The owner authorizes further investigation of the finding. Where a genuine stock CP/M bug is confirmed and software has no legitimate dependency on that incorrect behavior, BetterCP/M should correct it rather than reproduce it solely for historical fidelity. First distinguish an unintended bug from a documented CP/M contract, and examine plausible software dependencies. Do not treat stock CP/M behavior as automatically correct or automatically defective. The disposition applies to a confirmed defect, not to a premature change of the documented operator Ignore policy. No specific implementation, error return, retry policy, release target or TPA trade-off is authorized by this record.

## Alternatives

Preserving every historical bug would prioritize accidental behavior over correctness even where software compatibility is unaffected. Changing every historical error-path behavior without investigation could break documented expectations or valid applications. Both are rejected as blanket policies. Retain legitimate compatibility, investigate and correct confirmed defects with bounded regression qualification.

## Reason

Compatibility is a means of supporting existing software, not an end requiring historical defects without legitimate dependent software to remain. Independent comparison is needed before classifying an inherited behavior as a bug or assessing a BetterCP/M-specific allocation-state difference.

## Consequences

The next investigation must establish logical Close-error reachability separately from physical faults; examine persisted allocation-map integrity, ownership, later extension, deletion, reuse, exhaustion and recovery; and establish any actual compatibility dependency. It must identify any proposed remedy's effects on normal operations, error contracts, memory footprint, TPA and performance. Specific implementation and release authorization follow evidence and review. No production change was made here.

## Evidence

Checkpoints 03 and 04: 60 released-system fault cases and 60 matched-reference fault cases, plus six reference AS-04 normal-path controls. All five observed application-level Ignore outcomes matched when CKS was controlled. The first extent group's nonzero allocation-block counts differed (DRI 0, 8, 8 versus BetterCP/M 1, 9, 16 in the one-record Close, random extent transition and sequential rollover cases); consequences remain unverified. The owner-directed investigation is tracked at https://github.com/CPMArchives/BetterCPM/issues/823. The separate Standard logical Close-status issue has not been reproduced under a valid ordinary workload. Do not assert a confirmed stock or introduced defect from this evidence alone.
