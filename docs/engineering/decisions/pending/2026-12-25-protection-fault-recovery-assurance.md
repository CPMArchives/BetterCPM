# Qualify protection and post-fault recovery on actual failed-publication media

Subject: Family-wide filesystem acceptance
Category: Engineering assurance and compatibility
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 25 December 2026 · Standard 1.4.1, Banked 1.1 and matched stock DRI CP/M 2.2 · Implementer-selected elaboration of owner-approved AS-11 with stock comparator
Related: EDR-0860

## Context

Prior fault injection established historical Ignore behavior, extra ownership in BetterCP/M following denied publication, and an unqualified internal Close status path in Standard (#823). The owner requests continued exact stock comparison and consolidated defects, correcting confirmed inherited bugs without legitimate dependency.

## Decision

For F28/F29 and file attribute protection, compare both actual byte mutation and application diagnostic/control flow. Independently seed exact-name read-only files, protected-drive metadata and data operations, positive reset controls and cold checks. Preserve a detected mutation, halt and restore sacrificial bytes only while halted before subsequent cases. Separately protect after a successful write but before dirty Close, and compare pre-/post-F16 raw metadata. Use actual host permission-disabled disk images; distinguish Banked mount-level read-only detection from a Standard/DRI BIOS write error. For read-modify-write, trace real target-overlapping reads and writes; force prerequisite cache miss, isolate first and repeated errors, automatic retry, operator Ignore and abort; classify no matching preread as not injected. Retry failed operations with a fresh FCB after cold, never claim an Ignore status proves persistence. Use actual prior after-cold faulted images, not synthesized inconsistencies; preserve beyond-RC allocation. On separate copies repair missing/wrong records in place and force all existing owned blocks/slots to be reused by exhausting remaining resources first. Audit guest bytes/EOF, independent raw maps, unrelated bytes and cold persistence.

## Alternatives

Treating rejection as equivalent across implementations obscures false or misleading statuses; comparing raw bytes alone misses application control flow. Synthetic re-created fault images might omit premature allocations. Unqualified Delete on a mostly empty disk cannot establish exact ownership reclamation. A generic physical write failure does not test whether prerequisite read failure can corrupt neighboring records. Distinguish optional policy changes from documented contract, logical internal Close path from physical errors, and read-only image permission from physical switch.

## Reason

F28 explicitly promises temporary disk write protection; F30 is metadata mutation. DRI Appendix I documents File R/O for erase/rename while F19/F23 FF denotes missing file. Exact stock comparator distinguishes inherited behavior and existing improvements from introduced diagnostic/status defects without inferring data loss. Full exhaustion and exact reuse establish tested ownership recovery; not general crash atomicity or logical unchecked Close reachability.

## Consequences

226 applicable groups completed. 264 protection attempts: BetterCP/M 120/120 raw preserved; stock 132/144, 12 F30 system-attribute changes despite F28/F29, stock-only loophole. F19/F23 protected files remain intact; 20 BetterCP/M FF/continue vs 24 stock File R/O/terminate, documented shared compatibility divergence filed Standard #826, Banked #26. All 22 writable reset controls and exact raw outcomes pass. Dirty Close after F28: 10 BetterCP/M abort, 12 stock success without RC publication, all pre-Close bytes preserved. 22 host read-only images preserved and readable; Banked 6 R/O, Standard/stock 16 Bad Sector. 88 read-modify-write cases, 54 actual injections, 174 EIOs, 12 no matching preread excluded as fault successes, 6 automatic retries, 18 Ignore success/no persistence, 18 repeated-error abort, 12 first-error prompt/abort; no unsafe write; all 48 new-FCB retries succeed. 36 actual prior CCS failure images each tested repair and exact forced reclaim; 72/72 complete passed; 1,578 wrong/missing records restored, all 255 owned blocks and 39 slots reclaimed, unrelated bytes and cold verification intact. #823 updated; no persistent leak shown, but internal Close reachability and error propagation remain open. 14 Banked DRI988 groups NOT RUN. No production change, permanent ID or self-assessment.

## Evidence

Checkpoint 11 report, cumulative defect register, AS11 evidence zip and 1,040 restored hash-verified snapshots in 81 unique blobs, source, prior producer receipts and four negative-oracle controls. Fresh archive replay reproduced all counts. DRI original segment SHA-256 37466378becdd8dc931cb3a42c336c0fc436722f1b82d9ca1016ac7fd448d25c; runtime identity matches Checkpoint 10. DRI manual section 5 https://www.cpm.z80.de/manuals/archive/cpm22htm/ch5.htm and Appendix I https://www.cpm.z80.de/manuals/archive/cpm22htm/axi.htm ; immutable Standard source https://github.com/CPMArchives/BetterCPM/blob/81fcc62d9cb38b133567e9ddc9a74ac65e816b8c/src/bdos/unified.mac#L1305-L1406 and Banked https://github.com/CPMArchives/BetterCPM-Banked/blob/77b757ac574e30402049f25d9dee9be3be002607/src/bdos/unified.mac#L1236-L1337 . Issues https://github.com/CPMArchives/BetterCPM/issues/823 , https://github.com/CPMArchives/BetterCPM/issues/826 and https://github.com/CPMArchives/BetterCPM-Banked/issues/26 . Full report/defect register and evidence separately retained.
