# Separate physical fault recovery from successful storage qualification

Subject: Family-wide storage
Category: Engineering assurance and filesystem integrity
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 25 December 2026 · Standard 1.4.1 and Banked 1.1 · Owner-authorized assurance tests; implementer-selected experimental test method
Related: EDR-0860

## Context

Normal readback does not establish what happens to transfer status, directory metadata, cached data or operator recovery after an exhausted disk error. Physical errors and ordinary logical file statuses are distinct. The Standard project specification deliberately allows Ignore after Bad Sector, and abandons the caller on Control-C.

## Decision

Within the approved assurance plan, independently inject host-side EIO on identified disposable media after an explicit guest arm marker, without changing the released guest or simulator binaries. Distinguish fault-free controls, a single transient failure, repeated failure with explicit Ignore and repeated failure with Control-C. Record actual backend attempts, raw BDOS return, live data comparison, complete cold readback and independent disk metadata and unrelated-file checks. Keep unchanged historical behavior distinct from recommendations for a future compatibility/recovery policy. Do not treat return after Ignore or abort as proof of successful transfer or rollback.

## Alternatives

A source-only review cannot establish observable product behavior. Faults injected in modified BDOS code are useful for logical status-path tests but would not exercise the released host-to-guest physical failure interface. A generic corrupt disk or failed host launch cannot isolate intended transfers. Preserve separate future tests for partial writes, power loss, other geometries and physical hardware.

## Reason

The chosen method isolates targeted physical read/write failure, distinguishes true automatic retry from operator acknowledgment, and can reveal failures masked by success status, cached bytes or directory visibility. Negative and normal controls use the same fixture and published runtime.

## Consequences

The test harness requires a Linux host interposition provider and sacrificial media. The fault model performs no transfer on failure and disarms at the prompt, so it does not establish durability under permanent hardware failure or partial transfer. It does not redefine legacy CP/M Ignore, select a retry limit, approve a strict mode, or authorize a production change.

## Evidence

Engineering Assurance Checkpoint 03: 60 cases (five operations, four treatments, three released profiles) against checksum-matched Standard 1.4.1 and Banked 1.1 cpmsim guest images. All 15 normal controls passed; every intended fault was observed. Standard recovered from all five single failures, while both Banked linear-backend profiles presented Bad Sector after the first failure. Following Ignore, all three reported successful explicit Close despite failed publication, successful overwritten-record status despite unchanged payload, or successful read despite incorrect data. Banked also continued successfully across the two faulted implicit extent transitions with incomplete metadata, while Standard subsequently reported Disk R/O and abandoned the caller. Ctrl-C abandoned all 15 interrupted callers; all 60 returned to usable CCP and retained unrelated allocated blocks and reserved tracks. Released guest and simulator executables remained unchanged. The distinct Standard logical Close-status reachability question, historical reference compatibility, other target platforms, partial writes and interruption semantics remain open.
