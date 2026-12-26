# Require successful retry before continuing after a disk write error

Subject: BetterCP/M Standard BDOS disk recovery
Category: Compatibility and recovery
History: Accepted
Implementation: Experimental
Assessment: Unassessed
Record: 26 December 2026 · Owner approved ending false write success in both editions. The implementer selected the directory safeguard and operator controls.

## Context

CPMArchives/BetterCPM#823 and the Close investigation in CPMArchives/BetterCPM#829 distinguish physical errors from ordinary capacity failures. Ignore could convert a BIOS write failure into apparent success. An application could then discard its only good copy. The owner accepts the possibility of breaking a historical application that depends on continued execution.

## Decision

Resolve the write policy left open by the Close investigation. Offer Retry or Abort on failed writes, including failures reported during a write that requires a preliminary read. Preserve the BIOS write type on every retry. Apply the same rule to directory reads because unverified directory contents can become the basis of a subsequent write. Keep Ignore and Return for file-data read salvage only.

R or r repeats the operation. A, a or Ctrl-C clears pending directory writeback, signals cancellation and warm boots. Other keys redisplay the choices, except I, i or Return on file-data reads.

## Alternatives

Retaining write Ignore for compatibility leaves callers unable to detect lost data. Fixing Close alone misses data transfers. Forcing an immediate abort prevents recovery from transient faults. Allowing all reads to continue risks updating stale metadata. Removing all Ignore choices also removes a useful damaged-media salvage option.

## Reason

The operator can resolve a transient condition and retry without inventing a new application return code. The owner judged data integrity more important than hypothetical dependence on false success. No application census establishes the incidence of that dependence.

## Consequences

Unattended scripts may stall if they send Return. Abort ends the program and cannot roll back prior transfers. Ignored data reads may provide stale bytes. This policy covers errors reported to BDOS. It cannot detect a device silently losing acknowledged writes. Shared dispatch and compact directory-slot and record-number routines conserve resident space. Revisit if a reproducible compatibility need or a reliable application-level recovery interface emerges.

## Evidence

See src/bdos/unified.mac, tools/test_bdos_recovery.py and tools/test_mcl_abort.py. The assembled wrapper passed 128 cases covering read classes, three write types, repeated errors, invalid responses and cancellation. Disposable cpmsim guest trials covered 11 cases per tested profile both in isolation and combined with earlier corrective candidates. Standard passed the full retry-injected filesystem fixture with a 28-byte stack high-water mark. The assembled fixture remained 3447 bytes. The Close trace in CPMArchives/BetterCPM#829 exercises the interaction with directory publication. These are engineering simulations. Physical hardware and independent qualification remain outstanding.
